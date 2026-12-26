"""Local development server: `python -m mitro`. Vercel starts `main:app` itself."""

import uvicorn

if __name__ == "__main__":
    # psycopg needs a selector loop. Windows uses another loop by default.
    uvicorn.run("mitro.main:app", port=8000, loop="asyncio:SelectorEventLoop")
