from fastapi import FastAPI

app = FastAPI(title="Twiggy Genie")


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}
