# Changes needed in control_plane.py:
# 
# 1. Add import at top:
# from smart_mcp_control_plane.services.cost_analysis_executor import execute_cost_spike_analyzer
# from smart_mcp_control_plane.services.cost_spike_analyzer import CostSpikeAnalyzer
#
# 2. Add parameter to __init__: cost_spike_analyzer: CostSpikeAnalyzer,
# 3. In __init__, add: self.cost_spike_analyzer = cost_spike_analyzer
#
# 4. In _execute_tool, before the server fallback, add:
# if tool.name == "cost.analyze_spike":
#     return execute_cost_spike_analyzer(
#         self.cost_spike_analyzer,
#         self.default_workspace_id,
#         arguments,
#     )
