#!/bin/sh
# Duo 一行安装：克隆固定版本，然后运行 setup。
# Duo one-line install: clone a pinned version, then run setup.
#   curl -fsSL https://raw.githubusercontent.com/ZILINYE/codex-claude-duo/v1.1/install.sh | sh
# 可选环境变量 / Optional env: DUO_VERSION（tag，默认 v1.1）、DUO_SRC（安装目录，默认 ~/codex-claude-duo）。
# 整个脚本包在 main 中，下载中断时不会执行半截内容。
# Everything runs inside main, so a partial download never runs half a script.
set -eu

main() {
    version="${DUO_VERSION:-v1.1}"
    dir="${DUO_SRC:-$HOME/codex-claude-duo}"
    repo="${DUO_REPO:-https://github.com/ZILINYE/codex-claude-duo.git}"
    command -v git >/dev/null 2>&1 || { echo "需要先安装 Git。" >&2; exit 2; }
    if [ -d "$dir/.git" ]; then
        echo "更新 $dir 到 $version"
        git -C "$dir" fetch --depth 1 origin "refs/tags/$version:refs/tags/$version"
        git -C "$dir" -c advice.detachedHead=false checkout -q "$version"
    elif [ -e "$dir" ]; then
        echo "$dir 已存在且不是 Git 仓库。请用 DUO_SRC 指定其他目录。" >&2
        exit 2
    else
        echo "安装 $version 到 $dir"
        git -c advice.detachedHead=false clone -q --depth 1 --branch "$version" "$repo" "$dir"
    fi
    # 通过管道运行时 stdin 是脚本本身；登录需要终端输入。
    if (exec </dev/tty) 2>/dev/null; then
        exec sh "$dir/setup.sh" </dev/tty
    fi
    exec sh "$dir/setup.sh"
}

main "$@"
