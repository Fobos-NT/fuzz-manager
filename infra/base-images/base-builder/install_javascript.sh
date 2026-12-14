#!/bin/bash -eux
# Copyright 2022 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
################################################################################
# see installation instructions: https://github.com/nodesource/distributions#available-architectures
if [ -f /etc/altlinux-release ]; then
  apt-get update
  apt-get install -y nodejs npm
  npm install --global nyc
  exit 0
fi

apt-get update
apt-get install -y ca-certificates curl gnupg
mkdir -p /etc/apt/keyrings
curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key | gpg --dearmor -o /etc/apt/keyrings/nodesource.gpg

NODE_MAJOR=20
echo "deb [signed-by=/etc/apt/keyrings/nodesource.gpg] https://deb.nodesource.com/node_$NODE_MAJOR.x nodistro main" | tee /etc/apt/sources.list.d/nodesource.list

apt-get update
apt-get install nodejs -y

apt-get install -y --no-install-recommends cmake git lld ninja-build patch
mkdir -p /opt/jazzer
git clone --depth 1 --branch v4.0.0 \
  https://github.com/CodeIntelligenceTesting/jazzer.js /opt/jazzer/jazzer.js
cd /opt/jazzer/jazzer.js

# Adds custom-mutator support to Jazzer.js.
git apply /opt/jazzer-patches/jazzer-js.patch

# Backport https://github.com/llvm/llvm-project/commit/af2d76922b54fc347faac9727b0748387fea043f
# (-stale_corpus_timeout) into the compiler-rt snapshot fetched by CMake.
sed -i '/SOURCE_SUBDIR compiler-rt/a\  PATCH_COMMAND patch -p1 -i /opt/jazzer-patches/jazzer_libfuzzer.patch' \
  packages/fuzzer/CMakeLists.txt

npm ci
npm run build
npm run build --workspace=@jazzer.js/fuzzer

rm -rf .git packages/fuzzer/build

printf '#!/bin/sh\nexec node /opt/jazzer/jazzer.js/packages/core/dist/cli.js "$@"\n' \
  > /usr/local/bin/jazzer
chmod +x /usr/local/bin/jazzer
