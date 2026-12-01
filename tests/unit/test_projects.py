"""Política efectiva de fuentes en proyectos."""
from mind.auth.data_policy import SourcePolicy
from mind.projects.service import intersect_policy


def test_project_without_sources_blocks_external_tools():
    policy = intersect_policy([], SourcePolicy())
    assert policy.restricted is True
    assert policy.allowed == frozenset()
    assert policy.allows("external_db") is False


def test_project_ceiling_applies_to_unrestricted_role():
    policy = intersect_policy(
        ["external_db:mvtrade", "json:precios"],
        SourcePolicy(),
    )
    assert policy.allowed == frozenset({"external_db:mvtrade", "json:precios"})
    assert policy.allows("external_db:mvtrade") is True
    assert policy.allows("external_db:vcxp") is False
    assert policy.allows("json:precios") is True


def test_role_cannot_exceed_project_sources():
    role = SourcePolicy(restricted=True, allowed=frozenset({"external_db:vcxp"}))
    policy = intersect_policy(["external_db:mvtrade"], role)
    assert policy.allowed == frozenset()


def test_generic_db_source_intersects_table_level_permissions():
    role = SourcePolicy(
        restricted=True,
        allowed=frozenset({"db:ventas:mvtrade", "db:ventas:clientes"}),
    )
    policy = intersect_policy(["db:ventas"], role)
    assert policy.allowed == frozenset({"db:ventas:mvtrade", "db:ventas:clientes"})
    assert policy.allows_db("ventas") is True
    assert policy.allowed_db_tables("ventas") == frozenset({"mvtrade", "clientes"})


def test_table_source_allowed_by_generic_database_permission():
    role = SourcePolicy(restricted=True, allowed=frozenset({"db:ventas"}))
    policy = intersect_policy(["db:ventas:mvtrade"], role)
    assert policy.allowed == frozenset({"db:ventas:mvtrade"})
    assert policy.allowed_db_tables("ventas") == frozenset({"mvtrade"})


def test_generic_external_db_keeps_role_tables():
    role = SourcePolicy(
        restricted=True,
        allowed=frozenset({"external_db:mvtrade", "external_db:clientes"}),
    )
    policy = intersect_policy(["external_db"], role)
    assert policy.allowed == frozenset({"external_db:mvtrade", "external_db:clientes"})
    assert policy.allows("external_db") is False


def test_group_permission_allows_specific_project_source():
    role = SourcePolicy(restricted=True, allowed=frozenset({"ofima"}))
    policy = intersect_policy(["ofima:mvtrade"], role)
    assert policy.allowed == frozenset({"ofima:mvtrade"})
    assert policy.allows("ofima:mvtrade") is True


def test_unrelated_role_source_is_excluded():
    role = SourcePolicy(restricted=True, allowed=frozenset({"mail"}))
    policy = intersect_policy(["json:precios", "external_db:mvtrade"], role)
    assert policy.allowed == frozenset()
