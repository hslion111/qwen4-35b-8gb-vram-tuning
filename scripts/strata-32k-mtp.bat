@echo off
title Strata v0.2.28 Qwen4-35B-A3B-UD-IQ4_XS 32K + Q8_0 MTP
REM Replace <STRATA_ENGINE_EXE>, <PREPARED_MODEL_DIR>, and <PLE_GGUF_PATH> with your local paths.
REM Note: <PREPARED_MODEL_DIR>\mtp-rt-q8 must be converted from the 256-expert Q8_0 MTP GGUF.

set STRATA_EXE=<STRATA_ENGINE_EXE>
set MODEL_DIR=<PREPARED_MODEL_DIR>
set PLE_GGUF=<PLE_GGUF_PATH>

"%STRATA_EXE%" --serve ^
  --pack "%MODEL_DIR%\pack" ^
  --native "%MODEL_DIR%\trunk40.gguf" ^
  --native-dense-gguf "%MODEL_DIR%\trunk40.gguf" ^
  --ple-gguf "%PLE_GGUF%" ^
  --ple-io ram ^
  --expert-profile "%MODEL_DIR%\profile.bin" ^
  --expert-cache 1600 ^
  --expert-cache-per-layer ^
  --mtp "%MODEL_DIR%\mtp-rt-q8" ^
  --prefill 4096 ^
  --kv q4_0 ^
  --spec 3 ^
  --max-context 32768 ^
  --pool-workers 8 ^
  --conversation-cache-mib 10496 ^
  --host 127.0.0.1 ^
  --port 8080
if errorlevel 1 pause
