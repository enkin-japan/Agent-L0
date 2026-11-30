#!/usr/bin/env bash
# 第 2 期对照用的工作树副本（docs/plans/2026-11-18-context-economy-tools-playbooks.md §7.17；
# 事实依据 benchmarks/context_economy/phase2-two-tree-facts-20261122.md）。
#
#   phase2_build_tree.sh <目标目录> [补丁文件...]
#
# 从主检出（本脚本所在仓库）复制最小集合到 <目标目录>（真文件），建 backend/.venv 与
# backend/models 两个软链指回主检出，再按给出顺序 patch -p1 应用补丁。
# 只做本地文件复制：不起服务、不联网、不读任何密钥文件、不碰付费算力。
# 拒绝：目标目录已存在；目标目录或其任何上级在 git 仓库里（meta 会记下那个仓库的 HEAD）。
set -euo pipefail
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_CEILING_DIRECTORIES 2>/dev/null || true

die() { echo "phase2_build_tree: $*" >&2; exit 2; }

[ $# -ge 1 ] || die "用法：$0 <目标目录> [补丁文件...]"

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
[ -d "$SRC/.git" ] || die "源不是主检出（$SRC 下没有 .git）——请从主检出运行本脚本"
[ -d "$SRC/backend/.venv" ] && [ ! -L "$SRC/backend/.venv" ] || die "主检出 backend/.venv 不是真目录"
[ -d "$SRC/backend/models" ] || die "主检出 backend/models 不在"

DST_ARG="$1"; shift
PATCHES=()
for p in "$@"; do
  [ -f "$p" ] || die "补丁文件不在：$p"
  PATCHES+=("$(cd "$(dirname "$p")" && pwd -P)/$(basename "$p")")
done

# 目标目录：必须不存在（不覆盖、不删除任何东西）
if [ -e "$DST_ARG" ] || [ -L "$DST_ARG" ]; then
  die "目标已存在，拒绝：$DST_ARG"
fi
case "$DST_ARG" in /*) DST="$DST_ARG" ;; *) DST="$PWD/$DST_ARG" ;; esac

# 目标及其任何上级都不得在 git 仓库里：从最近的已存在上级起查
anc="$(dirname "$DST")"
while [ ! -d "$anc" ]; do anc="$(dirname "$anc")"; done
anc="$(cd "$anc" && pwd -P)"
if git -C "$anc" rev-parse --git-dir >/dev/null 2>&1; then
  die "目标的上级 $anc 在 git 仓库里，拒绝（副本不能放在任何 git 仓库里）"
fi

# 最小集合（§7.17）。目录项按目录整体复制，排除见 EXCLUDES。
ITEMS=(
  config.yaml
  skills
  docs/plans/demo-20261111/page.md
  backend/framework
  backend/scripts/tool_token_audit.py
  backend/benchmarks
  backend/tests
  benchmarks/context_knee
  benchmarks/context_economy
)
# results/：任何层级的同名目录都排除（toolsel/results 含私有主机名；backend/benchmarks/*/results、
# context_knee/results 是 gitignored 的本地产物）——不复制、不读取。benchmarks/data/ 不在 ITEMS 里，
# 本来就不会被复制（下方复制后自检仍断言它不存在），故不另设排除。
EXCLUDES=(
  --exclude=__pycache__/ --exclude=.pytest_cache/ --exclude=.DS_Store
  --exclude=results/
  --exclude=/context_economy/patches/           # 补丁本身不进副本（副本只是补丁应用后的结果）
  --exclude=.env* --exclude=.secrets.env --exclude=*.p8 --exclude=.keys/ --exclude=colab.env
)

mkdir -p "$(dirname "$DST")"
mkdir "$DST"     # 不带 -p：并发下若已被别人建出则失败，不覆盖
for it in "${ITEMS[@]}"; do
  [ -e "$SRC/$it" ] || die "最小集合缺件：$SRC/$it（目标 $DST 不完整）"
  parent="$(dirname "$it")"
  mkdir -p "$DST/$parent"
  rsync -a "${EXCLUDES[@]}" "$SRC/$it" "$DST/$parent/"
done

# 复制后自检：排除项一个都不能出现在副本里
leak="$(find "$DST" \( -name __pycache__ -o -name .pytest_cache -o -name '.env*' -o -name .secrets.env \
          -o -name '*.p8' -o -name .keys -o -name colab.env -o -name results -o -name .DS_Store \) -print | head -5)"
[ -z "$leak" ] || die "副本里出现了应排除的文件（目标 $DST 不完整/不可用）：$leak"
[ ! -e "$DST/benchmarks/context_economy/patches" ] || die "patches/ 被复制了（目标 $DST 不可用）"
[ ! -e "$DST/benchmarks/data" ] || die "benchmarks/data 被复制了（目标 $DST 不可用）"

# 软链：venv 与本地分词器目录（预算闸测试缺它会 skip 而不是红）
ln -s "$SRC/backend/.venv" "$DST/backend/.venv"
ln -s "$SRC/backend/models" "$DST/backend/models"

# 补丁：先整份 dry-run，再应用；任何一份失败即停
applied=()
for p in "${PATCHES[@]+"${PATCHES[@]}"}"; do
  if ! patch -p1 --dry-run --batch --forward -d "$DST" < "$p" >/dev/null; then
    patch -p1 --dry-run --batch --forward -d "$DST" < "$p" >&2 || true
    die "补丁 dry-run 失败：$p —— 目标 $DST 不完整（已应用：${applied[*]-无}）"
  fi
  if ! out="$(patch -p1 --batch --forward -d "$DST" < "$p" 2>&1)"; then
    echo "$out" >&2
    die "补丁应用失败：$p —— 目标 $DST 不完整（可能半应用；已完整应用：${applied[*]-无}）"
  fi
  if find "$DST" -name '*.rej' -print | grep -q .; then
    echo "$out" >&2
    die "补丁产生了 .rej：$p —— 目标 $DST 不完整"
  fi
  echo "$out" | grep -E "offset|fuzz" >&2 || true
  applied+=("$(basename "$p")")
done

sha16() { shasum -a 256 "$1" | cut -c1-16; }
echo "目标目录: $DST"
if [ ${#PATCHES[@]} -eq 0 ]; then
  echo "补丁: 无（零补丁树）"
else
  for p in "${PATCHES[@]}"; do echo "补丁: $(basename "$p")  sha256:$(sha16 "$p")  ($p)"; done
fi
echo "快照 backend/tests/data/model_visible_text.snap sha256: $(sha16 "$DST/backend/tests/data/model_visible_text.snap")"
