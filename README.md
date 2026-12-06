# miniserve
Lightweight inference server

From the MiniServe repository folder, manage the local `llama.cpp` server with:

```sh
./llama-server.sh start
./llama-server.sh status
./llama-server.sh stop
```

The launcher expects the `llama.cpp` checkout alongside the MiniServe folder. It writes its log to `.run/llama-server.log`.
