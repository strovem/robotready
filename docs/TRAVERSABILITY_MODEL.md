# Physical decisions and local review

The deterministic profile assessment remains the sole source of map compatibility and graph admission. Green is modeled compatibility, yellow is conditional, red is blocked and gray is unknown. A score is not a safety probability. Strict routing requires verified eligibility, access and physical checks. Exploratory candidates show uncertainty and do not gain permissions from local imagery.

The optional mobility field accepts wheeled, tracked, quadruped or custom. Use payload_category for delivery use. Old profiles may omit mobility. A label grants no physical capabilities. Enter actual profile constraints or explicit hypothetical scenarios. No gait dynamics, turning envelope simulation or power validation is implied.

On private segment inspection, the API reads up to 20 recent image rows by descending insertion ID and deduplicates content. This is not chronological sampling by capture date. It compares each photo's own surface classes with the robot's excluded terrain. A visible obstacle or human obstacle cue asks for free-space measurement against width plus both margins. Step cues show the robot-specific step limit. The labels are not dimensions. A missing, future or older-than-365-day capture is flagged. Conflicting manual cues are retained. Angles are pooled as sets, with an alignment check because different views can describe opposite sides of the street. Physical status from these images always remains unknown.

Nothing here transfers a hazard across streets, marks coverage as verified, clears a hard veto or certifies safety. Consult DATA_CONTRACT.md for baseline criteria and route modes.

## Alternative search policy

Choose ranking in the map route panel or POST /v1/routes/alternatives. The same profile gates and directed-segment expansion precede every search. Strict mode omits blocked, unknown and null-score arcs. Exploratory mode still omits blocked arcs. A conditional display layer can reflect uncertainty in a scored compatible edge or an underlying unknown status. Inspect the source status.

Let L be length, C the soft score coverage fraction and Q the modeled score divided by 100. For an unverified arc use C=Q=0 in these search formulas only. The original unknown values remain unchanged.

| ranking | Edge search cost |
|---|---|
| balanced | Existing score-weighted distance |
| distance | L |
| coverage | L × (1 − C + 0.000001) |
| risk | L × (1 − Q × C + 0.000001) |

The final term weakly prefers short ties. A configured exposure penalty adds its multiplier times uncertain length. Coverage minimizes cumulative missing-evidence distance, which can differ from maximizing percentage. Risk is a heuristic deficit and has no accident probability interpretation. If every edge is unverified both policies effectively rank by distance. Pareto comparisons for new modes include search cost alongside length, mean score and baseline cost, and remain limited to returned candidates. Local semantic hints are never graph inputs.
