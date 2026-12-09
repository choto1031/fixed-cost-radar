from fastapi import FastAPI


app = FastAPI(title="Fixed Cost Radar")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}

