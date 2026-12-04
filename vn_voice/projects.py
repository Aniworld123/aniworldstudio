import json
import os
import time
from typing import Any, Dict, List

PROJECTS_DIR = os.path.join("studio_data", "projects")


class ProjectManager:
    """Quản lý dự án và phiên bản (Project & Version Management)."""

    def __init__(self, base_dir: str = PROJECTS_DIR):
        self.base_dir = base_dir
        os.makedirs(self.base_dir, exist_ok=True)

    def list_projects(self) -> List[Dict[str, Any]]:
        items = []
        for fname in sorted(os.listdir(self.base_dir)):
            if fname.endswith(".json"):
                with open(os.path.join(self.base_dir, fname), "r", encoding="utf-8") as f:
                    data = json.load(f)
                    items.append({
                        "id": data["id"],
                        "name": data["name"],
                        "updated_at": data["updated_at"],
                        "versions_count": len(data.get("versions", [])),
                    })
        return items

    def save_version(self, project_id: str, name: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        path = os.path.join(self.base_dir, f"{project_id}.json")
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        else:
            data = {"id": project_id, "name": name, "created_at": now, "versions": []}

        version_num = len(data["versions"]) + 1
        data["name"] = name
        data["updated_at"] = now
        data["versions"].append({
            "version": f"v{version_num}",
            "saved_at": now,
            "data": payload,
        })

        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return data

    def get_project(self, project_id: str) -> Dict[str, Any]:
        path = os.path.join(self.base_dir, f"{project_id}.json")
        if not os.path.exists(path):
            raise FileNotFoundError(f"Không tìm thấy dự án '{project_id}'.")
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
