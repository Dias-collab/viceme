from app.agents.feasibility_agent import FeasibilityAgent


class VisionAgent(FeasibilityAgent):
    """Backward-compatible alias for older imports.

    New code should import FeasibilityAgent. The agent name remains
    `feasibility_agent` so traces and docs use the clearer domain term.
    """

    pass
