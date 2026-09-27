from app.models.organization import Role, role_at_least


def test_admin_passes_every_minimum():
    assert all(role_at_least(Role.ADMIN, r) for r in Role)


def test_viewer_only_passes_viewer():
    assert role_at_least(Role.VIEWER, Role.VIEWER)
    assert not role_at_least(Role.VIEWER, Role.EDITOR)
    assert not role_at_least(Role.VIEWER, Role.ADMIN)


def test_editor_is_between_viewer_and_admin():
    assert role_at_least(Role.EDITOR, Role.VIEWER)
    assert role_at_least(Role.EDITOR, Role.EDITOR)
    assert not role_at_least(Role.EDITOR, Role.ADMIN)
