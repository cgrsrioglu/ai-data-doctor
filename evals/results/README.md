# Published evaluation results

The runner writes these files. They are not edited by hand, except for the notes in `first_final_agent_failed`.

| File or folder | Content |
|---|---|
| `first_final_agent_failed/` | First evaluation on unseen files: **failed**. Console output and traces |
| `second_final_agent_failed/` | Second evaluation on unseen files: **failed** in run 2. Results and traces of both runs |
| `final_agent.*` | Third evaluation on unseen files: **all targets met in three runs**. Results and traces |
| `first_final_agent.*`, `second_final_agent.*` | The same two sets, scored again later as regression tests |
| `development_agent.*` | Development set, used for tuning |
| `*_rules.*` | Rules only, without AI. Not a measurement of the agent |
| `*_traces/` | Every request, tool call and answer of the agent, for each file |

In the two `_failed` folders the set is called `final`, because it had that name at the time.
All data is synthetic.
