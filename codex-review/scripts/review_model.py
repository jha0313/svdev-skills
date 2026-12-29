"""실제로 쓸 작성·검토 모델의 등급을 확인해요."""
# 2026-12-13 Codex CLI에서 확인한 기본 리뷰 모델.
DEFAULT_CODEX_REVIEW_MODEL = "gpt-6.3-astra"
DEFAULT_REVIEW_EFFORT = "high"
AUTHOR_ONLY = {"gpt-6.2-sol"}

MODELS = {
    "haiku": ("claude", 1), "sonnet": ("claude", 2),
    "opus": ("claude", 3), "gpt-6.2-sol": ("codex", 3),
    DEFAULT_CODEX_REVIEW_MODEL: ("codex", 3), "fable": ("claude", 4),
}
# 실제 기록에서 확인한 전체 ID. 새 모델이 나오면 여기에 한 줄만 더해요. 등급은 별칭의 것을 그대로 써요.
ALIASES = {
    "claude-opus-5-5": "opus",  # 2026-12-13 실 Claude CLI 리뷰의 modelUsage
    # 2026-12-21 Claude Code 세션 기록의 model 칸
    "claude-opus-5-6": "opus", "claude-sonnet-5-5": "sonnet", "claude-sonnet-5-6": "sonnet", "claude-fable-5-2": "fable",
}
EFFORTS = {"low": 0, "medium": 1, "high": 2}
# 두 공급자의 최상위 모델은 같은 등급으로 봐요. 둘이 만나면 effort만 비교해요. 최상위 모델이 바뀌면 여기를 고쳐요.
TOPS = {"claude": "fable", "codex": DEFAULT_CODEX_REVIEW_MODEL}


def model_name(model):
    return ALIASES.get(model, model) if isinstance(model, str) else None


def grade(model, effort):
    if not isinstance(model, str) or not isinstance(effort, str):
        return None
    identity = MODELS.get(model_name(model))
    depth = EFFORTS.get(effort)
    if identity is None or depth is None:
        return None
    provider, tier = identity
    return provider, (tier, depth)


def lower_grade(author, model, effort, *, author_model):
    """후보의 등급이 작성 등급보다 낮으면 True(후보의 등급을 모르면 True).
    등급표 그대로 비교해요. 두 공급자의 최상위 모델(TOPS)끼리 만날 때만 effort만 비교해요.
    공급자 조건은 여기서 보지 않아요. reviewer_problem이 따로 봐요."""
    reviewer = grade(model, effort)
    if reviewer is None:
        return True
    if {model_name(model), model_name(author_model)} == set(TOPS.values()):
        return reviewer[1][1] < author[1][1]
    return reviewer[1] < author[1]


def reviewer_problem(author, provider, model, effort, *, author_model):
    """확인된 작성자와 실제 실행 후보를 비교해요. 통과하면 None. 등급 비교는 lower_grade가 해요."""
    reviewer = grade(model, effort)
    if reviewer is None or reviewer[0] != provider:
        return "선택 후보의 모델·effort 등급을 확인할 수 없어요"
    if model_name(model) in AUTHOR_ONLY:
        return "이전 모델은 기존 작성물의 등급을 확인하는 데만 써요"
    if MODELS.get(model_name(author_model), (None,))[0] != author[0]:
        return "실제 작성 모델을 확인할 수 없어요"
    if provider == author[0]:
        return "독립 리뷰는 작성자와 다른 공급자가 맡아요"
    if lower_grade(author, model, effort, author_model=author_model):
        return "선택 후보의 등급이 작성 모델보다 낮아요"
    return None
