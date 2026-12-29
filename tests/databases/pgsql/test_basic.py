import contextlib
import pathlib

import pytest

from testsuite.databases.pgsql import control, discover, exceptions

SCHEMAS_DIR = pathlib.Path(__file__).parent.joinpath('schemas')


@pytest.fixture(scope='session')
def pgsql_local(pgsql_local_create):
    databases = discover.find_schemas('service', [SCHEMAS_DIR])
    return pgsql_local_create(list(databases.values()))


@pytest.mark.pgsql('testdb', files=['test_file_data.sql'])
def test_file_data(pgsql):
    cursor = pgsql['testdb'].cursor()

    cursor.execute('select * from foo order by id')
    assert cursor.fetchall() == [(1, 'one'), (2, 'two')]

    cursor.execute('select * from no_clean_table order by id')
    assert cursor.fetchall() == [(1, 'one'), (2, 'two')]


@pytest.mark.xfail(reason='errors from executing sql files must be propagated')
@pytest.mark.pgsql('testdb', files=['test_file_data.sql'])
def test_sql_error(pgsql):
    pass


def test_keep_db_after_failed_schema_change(
    request, pgsql_disabled, _pgsql_conninfo, tmp_path
):
    if pgsql_disabled:
        pytest.skip('PostgreSQL is disabled')

    request.getfixturevalue('_pgsql_service')
    schema = tmp_path / 'recovery.sql'

    def initialize(sql):
        schema.write_text(sql)
        database = discover.find_schemas('service', [tmp_path])['recovery']
        pg = control.PgControl(
            _pgsql_conninfo, verbose=0, skip_applied_schemas=True
        )
        with contextlib.closing(pg):
            pg.initialize()
            pg.initialize_sharded_db(database)
            conn = pg.get_connection_cached(database.shards[0].dbname)
            with conn.cursor() as cursor:
                cursor.execute("SELECT 'marker'::regclass::oid")
                return cursor.fetchone()[0]

    valid = 'CREATE TABLE marker (id integer)'
    original = initialize(valid)
    assert initialize(valid) == original
    with pytest.raises(exceptions.PostgresqlError):
        initialize('SELECT 1/0')
    assert initialize(valid) != original
