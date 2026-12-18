from app.db.session import prepare_asyncpg_url_and_args


def test_prepare_asyncpg_url_normalizes_neon_and_render_urls() -> None:
    neon_url = (
        "postgresql://user:pass@ep-cool-eu.neon.tech/neondb?sslmode=require&channel_binding=require"
    )
    clean_url, connect_args = prepare_asyncpg_url_and_args(neon_url)
    assert clean_url == "postgresql+asyncpg://user:pass@ep-cool-eu.neon.tech/neondb"
    assert connect_args == {"ssl": "require"}

    render_url = "postgres://radar:secret@dpg-123.frankfurt-postgres.render.com/radar_db"
    clean_render, render_args = prepare_asyncpg_url_and_args(render_url)
    assert (
        clean_render
        == "postgresql+asyncpg://radar:secret@dpg-123.frankfurt-postgres.render.com/radar_db"
    )
    assert render_args == {}

    local_url = "postgresql+asyncpg://radar:radar@localhost:5432/internship_radar"
    clean_local, local_args = prepare_asyncpg_url_and_args(local_url)
    assert clean_local == local_url
    assert local_args == {}
