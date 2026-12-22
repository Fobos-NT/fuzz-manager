#!/usr/bin/env python3

import os
import gitlab
import requests
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional
from dataclasses import dataclass
import re

from dotenv import load_dotenv
from pathlib import Path

ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
FT_STATS_RE = re.compile(r"#\d+\s+(?P<label>\w+)\b[^\r\n]*?\bft:\s*(?P<ft>\d+)")


# Любая сработка с одним из этих признаков блокирует весь проект.
DD_BLOCKING_FIELDS = (
    "active",
)


# default runner count
RUNNER_COUNT = 5


@dataclass
class TargetInfo:
    id: int
    name: str
    fuzz_target: Optional[str]
    path_with_namespace: str
    web_url: str
    main_branch_exists: bool
    has_gitlab_ci_file: bool
    last_modified: Optional[datetime]
    last_pipeline_run: Optional[datetime]
    default_branch: str
    mitigated_defect: Optional[datetime]
    priority_score: float = 0.0
    coverage_gain: Optional[int] = None
    total_fuzzing_time: int = 0


class FuzzingPipelineScheduler:
    def __init__(self, gitlab_url: str, private_token: str, group_id: int, dd_token: str, dd_url: str):
        """
        Инициализация планировщика
        :param gitlab_url: URL GitLab инстанса
        :param private_token: Personal Access Token (права: read_api, read_repository, write_repository)
        :param group_id: ID группы проектов для фаззинга
        """
        self.gl = gitlab.Gitlab(gitlab_url, private_token=private_token)

        self.group_id = group_id
        self.group = self.gl.groups.get(group_id)
        
        # defectdojo params
        self.dd_token = dd_token
        self.dd_url = dd_url

        self.running_pipelines = []

        self.coverage_bonus = 0.5
        self.defects_bonus = 0.3

        self.weights = {
            'last_success_pipeline': 0.1,
            'last_change': 0.2,
            'total_time': 0.4,
        }


    def get_fuzzing_projects(self) -> List[TargetInfo]:
        result: List[TargetInfo] = []
        excluded_projects = {"fuzz-manager"}

        self.running_pipelines = []
        self.active_targets = set()
        self.dd_project_cache = {}

        active_statuses = {
            "created",
            "waiting_for_resource",
            "preparing",
            "pending",
            "running",
        }

        try:
            self.dd_products_by_name = self.get_dd_products()
        except (
            requests.RequestException,
            ValueError,
            KeyError,
            TypeError,
        ) as error:
            print(f"Не удалось получить список продуктов DefectDojo: {error}")
            return []

        group = self.gl.groups.get(self.group_id, lazy=True)
        all_projects = group.projects.list(
            include_subgroups=True,
            iterator=True,
        )

        print(f"Получено продуктов DD: {sum(len(ids) for ids in self.dd_products_by_name.values())}")
        
        for project_stub in all_projects:
            try:
                project = self.gl.projects.get(project_stub.id)

                if project.name in excluded_projects:
                    continue

                if self.should_skip_project(project):
                    continue

                default_branch = project.default_branch or "main"
                has_gitlab_ci_file = False
                last_modified = None

                # Проверяем ветку по умолчанию
                try:
                    project.branches.get(default_branch)
                except gitlab.exceptions.GitlabGetError as error:
                    if error.response_code == 404:
                        continue
                    raise

                # Проверяем наличие .gitlab-ci.yml-файла
                try:
                    project.files.get(
                        file_path=".gitlab-ci.yml",
                        ref=default_branch,
                    )
                    has_gitlab_ci_file = True
                except gitlab.exceptions.GitlabGetError as error:
                    if error.response_code != 404:
                        raise

                # Дата последнего коммита общая для всех целей
                commits = project.commits.list(
                    ref_name=default_branch,
                    per_page=1,
                    get_all=False,
                )

                if commits:
                    last_modified = datetime.fromisoformat(commits[0].committed_date.replace("Z", "+00:00"))

                # Получаем все страницы пайплайнов выбранной ветки
                pipelines = project.pipelines.list(
                    ref=default_branch,
                    order_by="updated_at",
                    sort="desc",
                    per_page=100,
                    get_all=True,
                )

                # Проверяем последний пайплайн проекта
                if pipelines:
                    latest_pipeline = max(pipelines, key=lambda p: int(p.id))

                    if latest_pipeline.status == "failed":
                        self.create_failed_pipeline_issue(project, latest_pipeline)
                        continue

                # Учитываем работающие пайплайны до чтения переменных.
                for pipeline in pipelines:
                    if pipeline.status == "running":
                        self.running_pipelines.append(pipeline)

                # Для каждой цели храним список её пайплайнов.
                targets = {}

                for pipeline in pipelines:
                    variables = {
                        variable.key: variable.value
                        for variable in pipeline.variables.list(iterator=True)
                    }

                    # None означает цель по умолчанию из CI.
                    target_name = variables.get("FUZZ_TARGET")
                    target_key = (project.id, target_name)

                    if pipeline.status in active_statuses:
                        self.active_targets.add(target_key)

                    if target_name not in targets:
                        targets[target_name] = []

                    targets[target_name].append(pipeline)

                explicit_targets = {name for name in targets if name is not None}

                for target_name, target_pipelines in targets.items():
                    # Передаём историю только одной цели
                    success_pipeline = self.last_success_pipeline(target_pipelines)

                    if success_pipeline:
                        last_run_date = success_pipeline.updated_at
                    else:
                        last_run_date = project.created_at

                    last_pipeline_run = datetime.fromisoformat(
                        last_run_date.replace("Z", "+00:00")
                    )

                    total_time = self.total_fuzzing_time(target_pipelines)

                    coverage_gain = None

                    defects = self.defects_check(project, target_name, explicit_targets)

                    if defects is None:
                        continue

                    if success_pipeline:
                        try:
                            coverage_gain = self.metric_check(project, success_pipeline.id, target_name)
                        except gitlab.exceptions.GitlabError as error:
                            print(
                                f"Ошибка получения покрытия: проект {project.id}, "
                                f"цель {target_name!r}, пайплайн {success_pipeline.id}: {error}"
                                )

                    result.append(TargetInfo(
                        id=project.id,
                        name=project.name,
                        fuzz_target=target_name,
                        path_with_namespace=project.path_with_namespace,
                        web_url=project.web_url,
                        main_branch_exists=True,
                        has_gitlab_ci_file=has_gitlab_ci_file,
                        last_modified=last_modified,
                        last_pipeline_run=last_pipeline_run,
                        default_branch=default_branch,
                        coverage_gain=coverage_gain,
                        mitigated_defect=defects,

                        total_fuzzing_time=total_time,
                    ))

            except Exception as error:
                print(
                    f"Ошибка обработки проекта {project_stub.id}: {error}"
                )
                continue

        return result


    def project_ready(self, project: TargetInfo) -> bool:
        """Проверка, готов ли проект к запуску пайплайна"""
        return project.main_branch_exists and project.has_gitlab_ci_file


    def normalize(self, values: List[float]) -> List[float]:
        """Нормализация значений от 0 до 1"""
        if not values:
            return []
        min_v, max_v = min(values), max(values)
        if min_v == max_v:
            return [0.5 for _ in values]
        return [(v - min_v) / (max_v - min_v) for v in values]

        
    def prioritize_projects(self, projects: List[TargetInfo]) -> List[TargetInfo]: 
        now = datetime.now(timezone.utc)
        filtered_projects = []
        last_changes = []
        mitigated_defects = []
        mitigated_indices = []
        last_success_pipes = []
        total_time = []

        # Фильтрация и сбор данных
        for p in projects:
            if not self.project_ready(p):
                continue

            if (
                p.last_pipeline_run is None
                or p.last_modified is None
                or p.mitigated_defect is None
                ):
                continue

            if now - p.last_pipeline_run < timedelta(hours=24):
                continue

            filtered_projects.append(p)
            last_changes.append((now - p.last_modified).total_seconds())
            last_success_pipes.append((now - p.last_pipeline_run).total_seconds())
            total_time.append(p.total_fuzzing_time)

            if p.mitigated_defect != 0:
                mitigated_indices.append(len(filtered_projects) - 1)
                mitigated_defects.append((now - p.mitigated_defect).total_seconds())

        if not filtered_projects:
            return []

        # Нормализация: чем выше значение — тем выше приоритет
        norm_total_time = self.normalize(total_time)
        norm_last_success_pipe = self.normalize(last_success_pipes)
        norm_last_change = self.normalize(last_changes) 

        norm_mitigated_defect = [1.0] * len(filtered_projects)
        #  Нормализуем только реальные интервалы
        normalized_values = self.normalize(mitigated_defects)
        #   возвращаем результаты на позиции соответствующих проектов.
        for i, value in zip(mitigated_indices, normalized_values):
            norm_mitigated_defect[i] = value

        # Расчет итогового приоритета
        scored_projects = []
        for i, p in enumerate(filtered_projects):
            score = (
                norm_last_success_pipe[i] * self.weights['last_success_pipeline'] +
                (1.0 - norm_total_time[i]) * self.weights['total_time'] +
                (1.0 - norm_last_change[i]) * self.weights['last_change'] +
                (1.0 - norm_mitigated_defect[i]) * self.defects_bonus
            )

            if p.coverage_gain == 1:
                score += self.coverage_bonus

            p.priority_score = score
            scored_projects.append((score, p))

        # Сортировка по убыванию приоритета
        scored_projects.sort(reverse=True, key=lambda x: x[0])
        return [p for _, p in scored_projects]

    
    def get_available_runners(self) -> int:
        available_counter = 0
        required_tag = 'shell-executor'
        try:
            runners = self.group.runners.list(all=True)
            for r in runners:
                try:
                    runner = self.gl.runners.get(r.id)
                    if (
                        runner.runner_type == 'group_type' and
                        runner.active and
                        runner.online and # не знает занят ли раннер
                        any(g['id'] == self.group_id for g in runner.groups) and
                        required_tag in runner.tag_list
                    ):
                        available_counter += 1
                except Exception as e:
                    print(f"Ошибка при получении статуса раннера {r.id}: {e}")
                    continue
        except Exception as e:
            print(f"Ошибка при запросе раннеров: {e}")
            print(f"Используем значение по умолчанию для количества раннеров (переменная окружения RUNNER_COUNT): {RUNNER_COUNT}")
            available_counter = RUNNER_COUNT
        
        print(f"Доступных раннеров: {available_counter}")
        return available_counter


    def is_variable_set(self, var_name, pipelines, index):
        pipeline = pipelines[index]

        variables = list(pipeline.variables.list(iterator=True))

        for variable in variables:
            if variable.key == var_name:
                return True

        return False


    def last_success_pipeline(self, pipelines):
        for pipe in range(len(pipelines)):
            if (pipelines[pipe].status == "success") and self.is_variable_set("FUZZ_TIME", pipelines, pipe):
                return pipelines[pipe]

        return 0


    def metric_check(self, project, pipeline_id: int, target_name: str) -> Optional[int]:
        pipeline = project.pipelines.get(pipeline_id)

        fuzz_jobs = [job for job in pipeline.jobs.list(iterator=True) if job.stage == "fuzz"]

        if not fuzz_jobs:
            return None

        complete_data = True
        filename = f"out/{target_name}/fuzz_out/sydr-fuzz.log"

        for pipeline_job in fuzz_jobs:
            if pipeline_job.status != "success":
                complete_data = False
                continue

            job = project.jobs.get(pipeline_job.id)

            try:
                log_bytes = job.artifact(filename)
            except gitlab.exceptions.GitlabGetError as error:
                if error.response_code == 404:
                    complete_data = False
                    continue
                raise

            log_text = log_bytes.decode("utf-8", errors="replace")
            result = self.check_ft_growth(log_text)

            if result == 1:
                return 1

            if result is None:
                complete_data = False

        return 0 if complete_data else None


    def check_ft_growth(self, log_text: str):
        log_text = ANSI_ESCAPE_RE.sub("", log_text)

        initial_ft = None
        compared = False
        complete_data = True

        for line in log_text.splitlines():
            if "Starting fuzzing" in line:
                if initial_ft is not None and not compared:
                    complete_data = False

                initial_ft = None
                compared = False
                continue

            match = FT_STATS_RE.search(line)
            if match is None:
                continue

            current_ft = int(match.group("ft"))

            if match.group("label") == "INITED":
                if initial_ft is not None and not compared:
                    complete_data = False

                initial_ft = current_ft
                compared = False
                continue

            if initial_ft is None:
                continue

            compared = True

            if current_ft > initial_ft:
                return 1

        if initial_ft is None or not compared:
            return None

        return 0 if complete_data else None


    def get_dd_records(self, resource: str, filters: dict = None):
        url = f"{self.dd_url.rstrip('/')}/api/v2/{resource}/"
        headers = {"Authorization": f"Token {self.dd_token}"}
        records = []
        offset = 0

        while True:
            response = requests.get(
                url,
                headers=headers,
                params={
                    "limit": 100,
                    "offset": offset,
                    **(filters or {}),
                },
                timeout=30,
            )
            response.raise_for_status()

            data = response.json()
            page = data["results"]
            records.extend(page)

            if not data.get("next"):
                return records

            if not page:
                raise ValueError(f"Пустая страница DD с next: {resource}")

            offset += len(page)


    def defects_check(self, project, target_name, explicit_targets):
        if self.dd_products_by_name is None:
            return 0

        product_ids = self.dd_products_by_name.get(project.name, [])

        if not product_ids:
            return 0

        if len(product_ids) != 1:
            print(f"Проект {project.name}: несколько продуктов DD с одинаковым именем: {product_ids}")
            return None

        try:
            product_id = int(product_ids[0])

            if project.id not in self.dd_project_cache:
                engagements = self.get_dd_records("engagements", {"product": product_id})

                engagements_by_name = {}

                for engagement in engagements:
                    engagement_product = engagement["product"]

                    if isinstance(engagement_product, dict):
                        engagement_product = engagement_product["id"]

                    if int(engagement_product) != product_id:
                        continue

                    name = engagement["name"]

                    if name in engagements_by_name:
                        raise ValueError(f"Несколько engagements с именем {name!r}")

                    engagements_by_name[name] = int(engagement["id"])

                findings = self.get_dd_records("findings", {"test__engagement__product": product_id})

                self.dd_project_cache[project.id] = {
                    "engagements": engagements_by_name,
                    "findings": findings,
                    "test_ids": {},
                }

            dd_data = self.dd_project_cache[project.id]
            engagements = dd_data["engagements"]

            if target_name is not None:
                engagement_id = engagements.get(target_name)
            else:
                remaining = {
                    name: engagement_id
                    for name, engagement_id in engagements.items()
                    if name not in explicit_targets
                }

                if len(remaining) > 1:
                    print(f"Проект {project.name}: для дефолтной цели осталось несколько engagements: {list(remaining)}")
                    return None

                engagement_id = (
                    next(iter(remaining.values()))
                    if remaining
                    else None
                )

            if engagement_id is None:
                return 0

            dd_target_name = next(name for name, eid in engagements.items() if eid == engagement_id)

            if engagement_id not in dd_data["test_ids"]:
                tests = self.get_dd_records("tests", {"engagement": engagement_id})

                test_ids = set()

                for test in tests:
                    test_engagement = test["engagement"]

                    if isinstance(test_engagement, dict):
                        test_engagement = test_engagement["id"]

                    if int(test_engagement) == engagement_id:
                        test_ids.add(int(test["id"]))

                dd_data["test_ids"][engagement_id] = test_ids

            test_ids = dd_data["test_ids"][engagement_id]
            latest_mitigated = None

            for finding in dd_data["findings"]:
                finding_test = finding.get("test")

                if isinstance(finding_test, dict):
                    finding_test = finding_test["id"]

                if finding_test is None:
                    raise ValueError(f"У сработки DD {finding.get('id')} отсутствует test")

                if int(finding_test) not in test_ids:
                    continue

                if finding.get("active") is True or finding.get("risk_accepted") is True:
                    try:
                            self.create_dd_crash_issue(project, dd_target_name, finding.get("id"))
                    except (gitlab.exceptions.GitlabError, ValueError) as error:
                        print(
                            f"Не удалось создать issue: проект {project.name}, "
                            f"цель {dd_target_name}: {error}"
                        )
                    return None

                if finding.get("is_mitigated") is not True:
                    continue

                # Последняя по дате обнаружения; при равенстве — по ID.
                finding_key = date.fromisoformat(str(finding["date"])[:10]), int(finding["id"])

                if latest_mitigated is None or finding_key > latest_mitigated[0]:
                    latest_mitigated = (finding_key, finding)

            if latest_mitigated is None:
                return 0

            finding = latest_mitigated[1]
            mitigated_at = finding.get("mitigated")

            if not mitigated_at:
                raise ValueError(f"У закрытой сработки DD {finding['id']} нет даты mitigated")

            mitigated_date = datetime.fromisoformat(mitigated_at.replace("Z", "+00:00"))

            if mitigated_date.tzinfo is None:
                raise ValueError(f"У сработки DD {finding['id']} дата mitigated без часового пояса")

            return mitigated_date

        except (
            requests.RequestException,
            ValueError,
            KeyError,
            TypeError,
        ) as error:
            print(f"Ошибка проверки DD: проект {project.name}, цель {target_name!r}: {error}")
            return None


    def create_dd_crash_issue(self, project, target_name, dd_finding_id):
        title = f"[crashes] Cработки цели {target_name}"
        finding_link = f"- [Finding #{dd_finding_id}]({self.dd_url.rstrip('/')}/finding/{dd_finding_id})"

        for issue in project.issues.list(
            search="[crashes]",
            state="opened",
            iterator=True,
        ):
            if issue.title == title:
                return issue.iid

        users = self.gl.users.list(username="L.reviakin", get_all=False)
        
        assignee = next(
            (user for user in users if user.username.lower() == "l.reviakin"),
            None,
        )

        description = (
            "Сработки в DefectDojo:\n\n"
            f"{finding_link}"
        )

        issue = project.issues.create({"title": title, "description": description, "assignee_id": assignee.id})

        print(f"Создан issue #{issue.iid}: проект {project.name}, цель {target_name}")
        return issue.iid

    def create_failed_pipeline_issue(self, project, pipeline):
        title = "[CI] Последний пайплайн завершился с ошибкой"

        description = (
            "Последний пайплайн проекта завершился со статусом `failed`.\n\n"
            f"- Pipeline: [#{pipeline.id}]({pipeline.web_url})\n"
            f"- Ветка: `{pipeline.ref}`\n"
            f"- Commit: `{pipeline.sha[:8]}`\n"
        )

        # Проверяем, существует ли уже открытый Issue
        for issue in project.issues.list(
            search="[CI]",
            state="opened",
            iterator=True,
        ):
            if issue.title == title:
                # Обновляем ссылку на последний упавший пайплайн
                issue = project.issues.get(issue.iid)
                issue.description = description
                issue.save()
                return issue.iid

        users = self.gl.users.list(username="L.reviakin", get_all=False)
        
        assignee = next(
            (user for user in users if user.username.lower() == "l.reviakin"),
            None,
        )

        issue = project.issues.create({
            "title": title,
            "assignee_id": assignee.id,
            "description": description,
        })

        print(
            f"Создан Issue #{issue.iid}: проект {project.name}, "
            f"пайплайн {pipeline.id}"
        )

        return issue.iid

    def should_skip_project(self, project) -> Optional[int]:
        topics = set(project.topics or [])

        if "skip_ci" in topics:
            return 1

        return None


    def get_dd_products(self) -> dict[str, list[int]]:
        api_url = f"{self.dd_url.rstrip('/')}/api/v2"
        headers = {
            "Authorization": f"Token {self.dd_token}",
            "Accept": "application/json",
        }
        params = {
            "limit": 100,
            "offset": 0,
        }

        products_by_name = {}

        while True:
            response = requests.get(
                f"{api_url}/products/",
                headers=headers,
                params=params,
                timeout=15,
            )
            response.raise_for_status()

            data = response.json()
            products = data["results"]

            for product in products:
                products_by_name.setdefault(product["name"], []).append(int(product["id"]))

            if not data["next"]:
                break

            if not products:
                raise ValueError("DefectDojo вернул пустую страницу продуктов со ссылкой на следующую")

            params["offset"] += len(products)

        return products_by_name


    def total_fuzzing_time(self, target_pipelines):
        total_seconds = 0

        for pipeline in target_pipelines:
            if pipeline.status != "success":
                continue

            variables = {
                variable.key: variable.value
                for variable in pipeline.variables.list(iterator=True)
            }

            fuzz_time = str(variables.get("FUZZ_TIME", "100")).strip().lower()
            if fuzz_time.endswith("h"):
                seconds = int(fuzz_time[:-1]) * 3600
            elif fuzz_time.endswith("m"):
                seconds = int(fuzz_time[:-1]) * 60
            elif fuzz_time.endswith("s"):
                seconds = int(fuzz_time[:-1])
            else:
                seconds = int(fuzz_time)
            total_seconds += seconds

        return total_seconds



    def run_pipelines(self, prioritized_projects: List[TargetInfo], available_runners_count: int) -> None:
        if available_runners_count <= 0:
            print("Нет доступных раннеров для запуска пайплайнов.")
            return

        max_parallel = (available_runners_count - len(self.running_pipelines)) // 2

        for running_pipeline in self.running_pipelines:
            print(f"Запущенный пайплайн: {running_pipeline.web_url}")

        if max_parallel == 0:
            print("С учётом работающих пайплайнов и резерва мест нет.")
            return

        started = 0

        for project in prioritized_projects:
            if started >= max_parallel:
                print("Лимит запусков достигнут.")
                break

            if (not project.main_branch_exists or not project.has_gitlab_ci_file):
                continue

            target_key = (project.id, project.fuzz_target)

            if project.fuzz_target is not None:
                target_label = project.fuzz_target
            else:
                target_label = "по умолчанию из CI"

            # Проверяем конкретную цель, а не весь проект.
            if target_key in self.active_targets:
                print(
                    f"Пропуск {project.name}, цель {target_label}: "
                    f"пайплайн уже активен."
                )
                continue

            try:
                gitlab_project = self.gl.projects.get(project.id)

                variables = [
                    {"key": "FUZZ_TIME", "value": "36000"},
                ]

                # Для цели по умолчанию FUZZ_TARGET не передаём.
                if project.fuzz_target is not None:
                    variables.append({
                        "key": "FUZZ_TARGET",
                        "value": project.fuzz_target,
                    })

                print(
                    f"Запуск пайплайна: {project.name}, "
                    f"ветка {project.default_branch}, "
                    f"цель {target_label}"
                )

                pipeline = gitlab_project.pipelines.create({
                    "ref": project.default_branch,
                    "variables": variables,
                })

                started += 1
                self.active_targets.add(target_key)
                self.running_pipelines.append(pipeline)

                print(f"Создан пайплайн #{pipeline.id}: {pipeline.web_url}")

            except gitlab.exceptions.GitlabCreateError as error:
                print(
                    f"Ошибка создания пайплайна для {project.name}, "
                    f"цель {target_label}: {error.error_message}"
                )

            except Exception as error:
                print(
                    f"Не удалось запустить пайплайн для {project.name}, "
                    f"цель {target_label}: {error}"
                )


    def schedule_pipelines(self) -> None:
        print("Планирование запусков пайплайнов...")

        projects = self.get_fuzzing_projects()
        if not projects:
            print("Нет целей с подходящими успешными пайплайнами.")
            return

        prioritized_projects = self.prioritize_projects(projects)
        if not prioritized_projects:
            print("Нет целей, удовлетворяющих условиям для запуска.")
            return

        print("Приоритет целей для запуска (по убыванию):")
        for i, project in enumerate(prioritized_projects, start=1):
            if project.fuzz_target is not None:
                target_label = project.fuzz_target
            else:
                target_label = "по умолчанию из CI"
            print(f"{i}) {project.path_with_namespace} — цель: {target_label}, score: {project.priority_score:.4f}")
        print()

        #self.run_pipelines(prioritized_projects, self.get_available_runners())


if __name__ == "__main__":
    load_dotenv(Path(__file__).resolve().parent / ".env")
    GITLAB_URL = os.getenv("GITLAB_URL")


    GITLAB_URL = os.getenv("GITLAB_URL")
    PRIVATE_TOKEN = os.getenv("PRIVATE_TOKEN")
    GROUP_ID = int(os.getenv("GROUP_ID")) # ID фаззинг группы

    DD_TOKEN = os.getenv("DD_TOKEN")
    DD_URL = os.getenv("DOJO_URL")

    # if RUNNER_COUNT env is not set return default value
    RUNNER_COUNT = os.getenv("RUNNER_COUNT", default=RUNNER_COUNT)
    
    if not DD_TOKEN or not DD_URL:
        print("Параметры для DefectDojo не были установлены. Мы не будем учитывать имеющиеся падения при приоритизации фаззинг-проектов")

    scheduler = FuzzingPipelineScheduler(
        gitlab_url=GITLAB_URL,
        private_token=PRIVATE_TOKEN,
        group_id=GROUP_ID,
        dd_token=DD_TOKEN,
        dd_url=DD_URL
    )
    
    # Запуск планировщика
    scheduler.schedule_pipelines()
