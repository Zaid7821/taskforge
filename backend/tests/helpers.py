from conftest import ok


def create_project(s, key="WEB", template="scrum", name=None):
    return ok(
        s["client"].post(
            f"/api/v1/workspaces/{s['ws']['id']}/projects",
            json={"name": name or f"Project {key}", "key": key, "template": template},
        ),
        201,
    )


def config(client, project_id):
    return ok(client.get(f"/api/v1/projects/{project_id}/config"))


def type_id(cfg, kind):
    return next(t["id"] for t in cfg["types"] if t["kind"] == kind)


def status_id(cfg, name):
    return next(s["id"] for s in cfg["statuses"] if s["name"] == name)


def create_issue(client, project_id, summary="Issue", **fields):
    return ok(client.post(f"/api/v1/projects/{project_id}/issues", json={"summary": summary, **fields}), 201)
