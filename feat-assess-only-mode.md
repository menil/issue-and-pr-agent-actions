# AI Decision Record: assess new issues by default

## Context & Goal
`AGENT_AUTO` was on or off, and off by default. On, an assessment that passed the gate went
straight to a pull request. The goal is a verdict on every new trusted issue without any
per-repository setting, with the decision about a fix left to a person.

## Architecture & Key Decisions
- **Assess by default.** Unset or `assess` only assesses; `true` also fixes; any other value,
  such as `off`, starts nothing. Callers already pass the variable, so none needs a change.
- **An issue opened with `ready-to-implement` skips the opened run.** Both events fire. If the
  opened one assessed first, the labelled one would treat the verdict as read and override it.
- **Routing at run time.** A `route` step reads the issue's current labels and comments, since
  a queued event's payload can predate the assessment.
- **"Assessed" means the bot's own marked comment.** A typed marker must not skip it.
- **The label on an assessed issue overrides the gate.** The fix instructions still require a
  failing test before any change; code does not enforce that.
- **A daily limit of 0 still pauses everything.**

## Alternatives Considered & Rejected
- **Opt-in `assess` value, default off:** the first version of this change. Rejected because
  every repository would need a setting to get assessments.
- **A separate input or variable:** every caller would need an edit.
- **Assess again when the label is applied:** a second model run, mostly to repeat what the
  maintainer just read.
- **Keep the gate on the labelled path:** the label would do nothing visible on exactly the
  issues where a person had made a decision.

## Costs and known limits
- Every caller of `@v1` starts spending a model run per new trusted issue once released,
  and the assessment may run the caller's allowed commands. Without the token the run fails.
- A label applied while an assessment is running overrides a verdict not yet seen.
- A later label event can cancel a queued run in the caller's concurrency group.
- Not run on GitHub Actions; covered by unit tests and the expression evaluator.
