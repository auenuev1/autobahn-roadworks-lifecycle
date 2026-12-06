# Make it executable with chmod +x run_dagster.sh
#!/usr/bin/env bash
export DAGSTER_HOME="$PWD/.dagster_home"
mkdir -p "$DAGSTER_HOME"
caffeinate -is uv run dagster dev