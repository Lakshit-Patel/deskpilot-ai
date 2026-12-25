import os

import httpx
from dotenv import load_dotenv


def main() -> None:
    load_dotenv()
    with httpx.Client(base_url="http://127.0.0.1:8000", timeout=120, trust_env=False) as client:
        client.get("/health").raise_for_status()
        token = client.post("/demo/token", json={
            "employee_code": "E101", "demo_password": os.environ["DEMO_PASSWORD"],
        }).raise_for_status().json()["access_token"]
        client.headers["Authorization"] = "Bearer " + token
        for message in ("My leave balance", "My assigned assets", "Ticket #1",
                        "How many annual leave days do full-time staff get?",
                        "Show E102's leave balance", "Open ticket: Printer offline"):
            response = client.post("/chat", json={"message": message})
            result = response.json()
            print(response.status_code, result["route"], result["status"], result["answer"])


if __name__ == "__main__":
    main()
