#!/usr/bin/env bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

NETWORK_MODE=false
PORT="8501"
EXTRA_ARGS=()

while [[ $# -gt 0 ]]; do
    case "$1" in
        -n|--network|--lan)
            NETWORK_MODE=true
            shift
            ;;
        -p|--port)
            PORT="$2"
            shift 2
            ;;
        --url)
            export LM_STUDIO_URL="$2"
            shift 2
            ;;
        -h|--help)
            echo "Usage: ./run.bash [OPTIONS]"
            echo ""
            echo "Options:"
            echo "  -n, --network, --lan   Bind Streamlit to 0.0.0.0 so it is accessible on the local network"
            echo "  -p, --port <port>      Port to serve Streamlit on (default: 8501)"
            echo "      --url <url>        Set LM_STUDIO_URL for the app"
            echo "  -h, --help             Show this help message"
            exit 0
            ;;
        *)
            EXTRA_ARGS+=("$1")
            shift
            ;;
    esac
done

source .venv/bin/activate

STREAMLIT_ARGS=(--server.port "$PORT")
if [[ "$NETWORK_MODE" == "true" ]]; then
    STREAMLIT_ARGS+=(--server.address 0.0.0.0)
    LOCAL_IP=$(hostname -I 2>/dev/null | awk '{print $1}')
    echo "Deploying StudyAider on local network (0.0.0.0:$PORT)"
    if [[ -n "$LOCAL_IP" ]]; then
        echo "Network URL: http://${LOCAL_IP}:${PORT}"
    fi
fi

exec streamlit run app.py "${STREAMLIT_ARGS[@]}" "${EXTRA_ARGS[@]}"