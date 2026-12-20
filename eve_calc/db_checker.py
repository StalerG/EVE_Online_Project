import aiohttp
import asyncio

async def test():
    async with aiohttp.ClientSession() as session:
        async with session.get("https://esi.evetech.net/latest/locations/60003760/", timeout=aiohttp.ClientTimeout(total=10)) as resp:
            print("Status:", resp.status)
            data = await resp.json()
            print("Data:", data)
asyncio.run(test())