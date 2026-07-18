"""XTTS xizmatini test qilish."""
import httpx
import asyncio

async def test_health():
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get("http://127.0.0.1:8100/health")
            print(f"Status: {r.status_code}")
            print(f"Response: {r.json()}")
            return r.status_code == 200
    except Exception as e:
        print(f"Xato: {e}")
        return False

if __name__ == "__main__":
    result = asyncio.run(test_health())
    print(f"Test natijasi: {'Muvaffaqiyatli' if result else 'Muvaffaqiyatsiz'}")
