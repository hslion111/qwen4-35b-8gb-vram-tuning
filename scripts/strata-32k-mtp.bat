@echo off
title Strata v0.2.28 Qwen4-35B-A3B-UD-IQ4_XS 32K + Q8_0 MTP (Optimized w15 + draft_vocab)
REM Replace placeholders in both this script and ./profiles/strata-32k-mtp.json before running.
REM Tip: Copy control\data\draft_vocab.bin into <PREPARED_MODEL_DIR>\mtp-rt-q8\draft_vocab.bin (do NOT add --mtp-q4 all).

set STRATA_PY_EXE=<STRATA_PYTHON_EXE>
set STRATA_CTL=<STRATA_CONTROL_PY>
set PROFILE_JSON=%~dp0profiles\strata-32k-mtp.json

"%STRATA_PY_EXE%" "%STRATA_CTL%" serve --profile "%PROFILE_JSON%" --host 127.0.0.1 --port 8080 --offline --quiet
if errorlevel 1 pause
