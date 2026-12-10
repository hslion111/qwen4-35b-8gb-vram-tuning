@echo off
title Strata v0.2.28 Qwen4-35B-A3B-UD-IQ4_XS 128K (Optimized w15 + Global Cache)
REM Replace placeholders in both this script and ./profiles/strata-128k.json before running.
REM Tip: Record a real workload profile via --expert-profile-save profile.bin for best hit rate.
REM For 256K context, change --max-context 131072 to 262144 in the profile JSON.

set STRATA_PY_EXE=<STRATA_PYTHON_EXE>
set STRATA_CTL=<STRATA_CONTROL_PY>
set PROFILE_JSON=%~dp0profiles\strata-128k.json

"%STRATA_PY_EXE%" "%STRATA_CTL%" serve --profile "%PROFILE_JSON%" --host 127.0.0.1 --port 8080 --offline --quiet
if errorlevel 1 pause
