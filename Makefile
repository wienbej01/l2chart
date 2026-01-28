.PHONY: help install test lint format demo clean

help:
	@echo "L2Viz Makefile"
	@echo ""
	@echo "Targets:"
	@echo "  install    - Install package in development mode"
	@echo "  test       - Run test suite"
	@echo "  lint       - Run linting checks"
	@echo "  format     - Format code"
	@echo "  demo       - Run demo replay session"
	@echo "  clean      - Remove build artifacts"

install:
	uv pip install -e .

test:
	pytest tests/ -v

lint:
	ruff check l2viz/ tests/

format:
	ruff format l2viz/ tests/

demo:
	@echo "=========================================="
	@echo "L2Viz Demo - Replay Session (UI)"
	@echo "=========================================="
	@echo ""
	@echo "NOTE: This recording has quotes/depth only (no trades)."
	@echo "You will see DOM and heatmap updates."
	@echo ""
	@echo "Replay will run at 2x speed so you can see updates."
	@echo "The session is ~7.5 hours of data."
	@echo ""
	@if [ -d "./recordings/date=2026-01-27/session_id=20260127_1769570293" ]; then \
		python -m l2viz ui \
			--mode replay \
			--session ./recordings/date=2026-01-27/session_id=20260127_1769570293 \
			--speed 2; \
	else \
		echo "ERROR: Demo recording not found."; \
		exit 1; \
	fi

clean:
	rm -rf build/ dist/ *.egg-info
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
