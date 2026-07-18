"""XTTS xizmatini ishga tushiruvchi skript."""
import sys
import uvicorn

if __name__ == "__main__":
    print("XTTS xizmati ishga tushmoqda...")
    print(f"Python versiyasi: {sys.version}")
    try:
        uvicorn.run(
            "xtts_service.app:app",
            host="127.0.0.1",
            port=8100,
            log_level="info"
        )
    except Exception as e:
        print(f"Xato: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
