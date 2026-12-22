import asyncio
from .service import main

while True:
    # A fresh event loop cancels all jobs before opening another account's database.
    asyncio.run(main())
