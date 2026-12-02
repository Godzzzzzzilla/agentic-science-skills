# Quality gates — 科研数据图表生成与编辑

只使用来源中的数值与单位；表格/CSV 逐行追溯；图例、坐标、分类与数据严格对应；可由同一 spec 重绘。

## Gate list

1. Every entity/relation/data row has a source quote or a documented `not_reported`.
2. Arrow direction matches a source verb; inhibition uses a T-bar, not an arrowhead.
3. Numbers and units are copied, not normalised; `n` is reported only if the source gives it.
4. SVG text stays editable; PPTX keeps real slide XML and template master/layout/theme.
5. Slides: one claim, one evidence anchor, one speaker note; page count within limit.
6. Preview is a real render when a renderer exists; otherwise the fallback is labelled.
7. `verification.passed=true` and `status=success` only when no unsourced item remains.
