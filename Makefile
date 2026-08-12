# AuditChain Guard — local dev Makefile
# Use:  make help
#       make install
#       make run            # foreground, all three processes
#       make start          # background, all three processes
#       make stop
#       make status
#       make tail
#       make clean

PY      ?= python
PIP     ?= $(PY) -m pip
HOST    ?= 127.0.0.1
SRVPORT ?= 8000
DASHPORT?= 8501
LOGS    := logs
PIDFILE := .pids

.PHONY: help install run start stop status tail clean test lint

help:
	@echo "AuditChain Guard — make targets"
	@echo "  install     install runtime + dev deps"
	@echo "  run         foreground: server + dashboard + agent (Ctrl-C to stop)"
	@echo "  start       background: spawn server, dashboard, agent; write PIDs"
	@echo "  stop        kill background processes"
	@echo "  status      show PID status + health"
	@echo "  tail        follow server log"
	@echo "  test        pytest with coverage"
	@echo "  lint        ruff + mypy"
	@echo "  clean       remove __pycache__, .pytest_cache, logs"

install:
	$(PIP) install -r requirements-dev.txt
	@if [ ! -f .env ]; then cp .env.example .env; echo "[+] .env created from .env.example"; fi
	@mkdir -p $(LOGS)

run:
	@trap 'kill 0' INT TERM; \
	$(PY) server.py                              & echo "server    $!" ; \
	sleep 2; \
	GRC_SERVER_URL=http://localhost:$(SRVPORT) $(PY) -m streamlit run dashboard.py \
	  --server.port $(DASHPORT) --server.address $(HOST) & echo "dashboard $!"; \
	GRC_SERVER_URL=http://localhost:$(SRVPORT) GRC_AGENT_ID=Agent_01 $(PY) agent.py & echo "agent    $!"; \
	wait

start:
	@mkdir -p $(LOGS) && rm -f $(PIDFILE)
	@$(PY) server.py > $(LOGS)/server.log    2>&1 & echo $$! >> $(PIDFILE)
	@sleep 2
	@GRC_SERVER_URL=http://localhost:$(SRVPORT) $(PY) -m streamlit run dashboard.py \
	  --server.port $(DASHPORT) --server.address $(HOST) \
	  > $(LOGS)/dashboard.log 2>&1 & echo $$! >> $(PIDFILE)
	@GRC_SERVER_URL=http://localhost:$(SRVPORT) GRC_AGENT_ID=Agent_01 $(PY) agent.py \
	  > $(LOGS)/agent.log    2>&1 & echo $$! >> $(PIDFILE)
	@sleep 1
	@echo "[+] Started. Logs in $(LOGS)/. Use 'make status' to check."

stop:
	@if [ -f $(PIDFILE) ]; then \
	  while read pid; do \
	    kill $$pid 2>/dev/null && echo "[-] killed $$pid" || echo "[!] no pid $$pid"; \
	  done < $(PIDFILE); \
	  rm -f $(PIDFILE); \
	else \
	  echo "[!] no $(PIDFILE); nothing to stop"; \
	fi

status:
	@echo "--- processes ---"
	@if [ -f $(PIDFILE) ]; then \
	  while read pid; do \
	    if kill -0 $$pid 2>/dev/null; then echo "  PID $$pid  alive"; \
	    else echo "  PID $$pid  dead"; fi; \
	  done < $(PIDFILE); \
	else \
	  echo "  (no PIDs recorded)"; \
	fi
	@echo "--- health ---"
	@curl -sf http://localhost:$(SRVPORT)/healthz && echo "  server /healthz OK" || echo "  server /healthz FAIL"
	@curl -sf http://localhost:$(SRVPORT)/readyz  > /dev/null && echo "  server /readyz  OK" || echo "  server /readyz  FAIL"

tail:
	tail -F $(LOGS)/server.log

test:
	$(PY) -m pytest --cov=app --cov-report=term-missing

lint:
	$(PY) -m ruff check .
	$(PY) -m mypy app

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache __pycache__ */__pycache__ */*/__pycache__ logs
