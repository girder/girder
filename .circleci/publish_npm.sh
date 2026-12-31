#!/bin/bash
set -e
# Publish npm packages for selected locations.
# Every package is installed, versioned, packed (its prepack script builds
# it), and checked before any is published, and the checked tarballs are what
# get published.  Publishing authenticates through CircleCI OIDC.  With
# --dry-run, everything runs except the upload.
# A package whose version is already on the registry is skipped, so that a
# publish run that failed part way (for instance, because of a trusted
# publishing configuration problem) can be rerun once the problem is fixed
# without failing on the packages that did get published.

dry_run=()
if [[ "$1" == "--dry-run" ]]; then
  dry_run=(--dry-run --tag dry-run)
fi

script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

export npm_config_prefix="$HOME/.npm-global"
npm install -g 'npm@^11.5.1'
export PATH="$npm_config_prefix/bin:$PATH"
hash -r
npm --version

GIT_VERSION=$(git describe --tags)
readonly GIT_VERSION
readonly PUBLISHED_NPM_PACKAGES=(
  # Published Fontello is used by all builds, and is critical to publish
  girder/web/fontello
  # These lint configs are used by downstream plugins
  girder/web/eslint-config
  girder/web/pug-lint-config
  # The raw JS source is used by some downstream 'external builds'
  girder/web
  # These plugins were published to support downstream external builds, and should be kept updated
  plugins/jobs/girder_jobs/web_client
  plugins/oauth/girder_oauth/web_client
  plugins/gravatar/girder_gravatar/web_client
)

# Files a package must contain beyond what its package.json declares
required_files() {
  case "$1" in
    girder/web)
      # The full source tree for downstream external builds
      echo dist-lib/src/index.ts dist-lib/src/views/App.js
      ;;
  esac
}

pack_root=$(mktemp -d)
trap 'rm -rf "$pack_root"' EXIT
tarballs=()
package_specs=()
for directory in "${PUBLISHED_NPM_PACKAGES[@]}"; do
  pushd "$directory"
  npm ci
  npm version --allow-same-version --no-git-tag-version "$GIT_VERSION"
  pack_dir="$pack_root/${directory//\//_}"
  mkdir "$pack_dir"
  npm pack --pack-destination "$pack_dir"
  tarball=("$pack_dir"/*.tgz)
  # shellcheck disable=SC2046
  node "$script_dir/check_npm_package.js" "${tarball[0]}" $(required_files "$directory")
  tarballs+=("${tarball[0]}")
  package_specs+=("$(node -p 'require("./package.json").name + "@" + require("./package.json").version')")
  popd
done

for i in "${!tarballs[@]}"; do
  package_spec=${package_specs[$i]}
  # npm view prints the version when it is on the registry and fails with a
  # 404 when it is not
  if [[ -n "$(npm view "$package_spec" version 2>/dev/null || true)" ]]; then
    echo "Skipping $package_spec: already published"
    continue
  fi
  if [[ ${#dry_run[@]} -eq 0 ]]; then
    NPM_ID_TOKEN=$(circleci run oidc get --claims '{"aud": "npm:registry.npmjs.org"}')
    export NPM_ID_TOKEN
  fi
  npm publish "${tarballs[$i]}" --loglevel warn --access public "${dry_run[@]}"
done
