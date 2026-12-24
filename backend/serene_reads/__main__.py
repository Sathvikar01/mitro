"""Local development server: `python -m serene_reads`. Vercel starts `main:app` itself."""

import uvicorn

if __name__ == "__main__":
    # psycopg needs a selector loop. Windows uses another loop by default.
    uvicorn.run("serene_reads.main:app", port=8000, loop="asyncio:SelectorEventLoop")
