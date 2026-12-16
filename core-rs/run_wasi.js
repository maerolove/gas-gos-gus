// Запуск core.wasm (wasm32-wasip1) через встроенный WASI в Node 24.
const { WASI } = require("node:wasi");
const fs = require("fs");
const path = require("path");

const wasmPath = path.join(__dirname, "target", "wasm32-wasip1", "release", "core.wasm");
const argv = process.argv.slice(2);
const args = argv.length ? ["core", ...argv] : ["core", "контейнер не стартует после деплоя"];

const wasi = new WASI({ version: "preview1", args, env: {}, preopens: {} });
const bytes = fs.readFileSync(wasmPath);
WebAssembly.instantiate(bytes, wasi.getImportObject()).then(({ instance }) => {
  wasi.start(instance);
});
