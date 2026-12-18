# Physical decisions and local review

The deterministic profile assessment remains the sole source of map compatibility and graph admission. Green is modeled compatibility, yellow is conditional, red is blocked and gray is unknown. A score is not a safety probability. Strict routing requires verified eligibility, access and physical checks. Exploratory candidates show uncertainty and do not gain permissions from local imagery.

The optional mobility field accepts wheeled, tracked, quadruped or custom. Use payload_category for delivery use. Old profiles may omit mobility. A label grants no physical capabilities. Enter actual profile constraints or explicit hypothetical scenarios. No gait dynamics, turning envelope simulation or power validation is implied.

On private segment inspection, the API reads up to 20 recent image rows by descending insertion ID and deduplicates content. This is not chronological sampling by capture date. It compares each photo's own surface classes with the robot's excluded terrain. A visible obstacle or human obstacle cue asks for free-space measurement against width plus both margins. Step cues show the robot-specific step limit. The labels are not dimensions. A missing, future or older-than-365-day capture is flagged. Conflicting manual cues are retained. Angles are pooled as sets, with an alignment check because different views can describe opposite sides of the street. Physical status from these images always remains unknown.

Nothing here transfers a hazard across streets, marks coverage as verified, clears a hard veto or certifies safety. Consult DATA_CONTRACT.md for baseline criteria and route modes.
