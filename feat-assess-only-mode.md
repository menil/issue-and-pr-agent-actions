# AI Decision Record: assess-only mode for new issues

## Context & Goal
`AGENT_AUTO` was on or off. On, an assessment that passed the gate went straight to a pull
request, so there was no way to get a verdict automatically and decide about the fix later.
An issue with an open design question could become a partial pull request.

## Architecture & Key Decisions
- **A third value of `AGENT_AUTO`, `assess`.** Callers already pass the variable as an input,
  so no caller workflow has to change.
- **Routing at run time.** A `route` step reads the issue's current labels and comments. A
  label applied while an assessment is running is queued behind it with an event payload
  from before the assessment existed, so the job's `if:` alone would drop the request.
- **"Assessed" means the bot's own marked comment.** Anyone can type the marker, and a typed
  one must not skip the assessment.
- **The label on an assessed issue overrides the gate.** The maintainer applies it after
  reading the verdict. The fix instructions still require a failing test before any change;
  code does not enforce that.
- **A daily limit of 0 still pauses everything**, including the straight-to-fix path, which
  makes no assessment and so is not otherwise counted against the limit.

## Alternatives Considered & Rejected
- **A separate input or variable:** every caller would need an edit.
- **Assess again when the label is applied:** a second model run, mostly to repeat what the
  maintainer just read. A maintainer who edited the issue can delete the assessment comment.
- **Keep the gate on the labelled path:** the label would then do nothing visible on exactly
  the issues where a person had made a decision.
- **Read the stored verdict back from `repro:`/`effort:` labels:** unnecessary once the
  label overrides the gate.

## Not verified
Covered by unit tests and the workflow-expression evaluator only; not run on GitHub Actions.
