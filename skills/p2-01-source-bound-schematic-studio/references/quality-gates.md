# Quality gates — 科研示意图生成与编辑

实体—关系抽取、拓扑分层布局、箭头方向语义、图例与来源锚点、可继续编辑的矢量源文件。

## Gate list

1. Every entity/relation/data row has a source quote or a documented `not_reported`.
2. Arrow direction matches a source verb; inhibition uses a T-bar, not an arrowhead.
3. Numbers and units are copied, not normalised; `n` is reported only if the source gives it.
4. SVG text stays editable; PPTX keeps real slide XML and template master/layout/theme.
5. Slides: one claim, one evidence anchor, one speaker note; page count within limit.
6. Preview is a real render when a renderer exists; otherwise the fallback is labelled.
7. `verification.passed=true` and `status=success` only when no unsourced item remains.
