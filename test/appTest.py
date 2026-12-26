from types import SimpleNamespace as NS
import pytest


def make_sim(laps, last, invalid=False, pits=False, track=b"Le Mans\0",
             car=b"Garage 56\0", car_class=b"GARAGE 56 NASCAR\0", has_vahicle=True):
    player_scoring = NS(
        mDriverName=b"Tester\0",
        mVehicleName=car,
        mVehicleClass=car_class,
        mTotalLaps=laps,
        mLastLapTime=last,
        mInPits=pits,
    )
    telemetry = NS(
        playerHasVehicle=has_vahicle,
        playerVehicleIdx=0,
        telemInfo=[NS(mLapInvalidated=invalid)],
    )
    scoring = NS(
        scoringInfo=NS(
            mTrackName=track),
        vehScoringInfo=[player_scoring]
    )
    return NS(LMUData=NS(telemetry=telemetry, scoring=scoring))


def drive(app, state, laps, last, **kwargs):
    for lap in laps:
        app.tick(make_sim(lap, last, **kwargs), state)


@pytest.mark.parametrize("seconds, expected", [
    (61.121, "1:01:121"),
    (122.242, "2:02:242"),
    (59.5, "0:59:500"),
    (83.9996, "1:24:000"),
    (120, "2:00:000"),
])
def test_format_time(app, seconds, expected):
    assert str(app.format_time(seconds)) == expected


def test_first_reading(app):
    state = app.SessionState()
    app.tick(make_sim(0, -1), state)
    assert state.lap_number == 0
    assert app.mock_db_calls == []


def first_reading_only_syncs(app):
    state = app.SessionState()
    app.tick(make_sim(0, -1), state)
    drive(app, state, range(1, 6), 100.0)
    assert len(app.mock_db_calls) == 1
    payload = app.mock_db_calls[0]
    assert payload["p_name"] == "Tester"
    assert payload["p_track"] == "Le Mans"
    assert payload["p_class"] == "GARAGE 56 NASCAR"
    assert payload["p_car"] == "Garage 56"
    assert payload["p_avg_s"] == 100.0
    assert payload["p_avg_text"] == "1:40:000"

def test_invalid_lap(app):
    state = app.SessionState()
    app.tick(make_sim(0, -1), state)
    drive(app, state, range(1, 4), 100.0)
    app.tick(make_sim(4, 100.00, invalid = True), state)
    assert state.laps == [100.0, 100.0]
    assert app.mock_db.calls == []

def test_only_improvements_are_sent(app):
    state = app.SessionState()
    app.tick(make_sim(0, -1), state)
    drive(app, state, range(1, 7), 100.0)
    sent = len(app.mock_db.calls)
    drive(app, state, range(7, 14), 102.0)
    assert len(app.mock_db.calls) == sent
    drive(app, state, range(14, 21), 99.0)
    assert len(app.mock_db.calls) > sent
    assert app.mock_db.calls[-1]["p_avg_s"] == 99.0

def test_session_restart_resets_state(app):
    state = app.SessionState()
    app.tick(make_sim(0, -1), state)
    drive(app, state, range(1, 9), 100.0)
    app.tick(make_sim(0, -1), state)           # licznik okrążeń spadł: nowa sesja
    assert state.laps == [] and state.lap_number == 0
    drive(app, state, range(1, 8), 40.0)
    assert app.mock_db.calls[-1]["p_avg_s"] == 40.0

def test_better_lap_after_five_laps(app):
    state = app.SessionState()
    app.tick(make_sim(0, -1), state)
    drive(app, state, range(1, 9), 100.0)
    assert len(app.mock_db.calls) == 1
    drive(app, state, range(9, 10), 99.0)
    assert len(app.mock_db.calls) == 2

def test_each_track_has_its_own_best(app):
    state = app.SessionState()
    app.tick(make_sim(0, -1), state)
    drive(app, state, range(1, 8), 100.0)
    app.tick(make_sim(0, -1, track=b"Spa\0"), state)
    assert state.laps == []
    drive(app, state, range(1, 8), 300.0, track=b"Spa\0")
    assert app.mock_db.calls[-1]["p_track"] == "Spa"
    assert app.mock_db.calls[-1]["p_avg_s"] == 300.0

def test_network_error_is_retried_on_next_lap(app):
    app.mock_db.fail = True
    state = app.SessionState()
    app.tick(make_sim(0, -1), state)
    drive(app, state, range(1, 9), 70.0)
    assert len(app.mock_db.calls) >= 3
    assert not app.local_best

def test_result_rejected_by_database_is_remembered(app):
    app.mock_db.result = False
    state = app.SessionState()
    app.tick(make_sim(0, -1), state)
    drive(app, state, range(1, 7), 70.0)
    assert len(app.mock_db.calls) == 1
    assert state.combo in app.local_best
    drive(app, state, [7], 70.0)                 # ta sama średnia nie jest wysyłana ponownie
    assert len(app.mock_db.calls) == 1

def test_no_vehicle_does_nothing(app):
    state = app.SessionState()
    app.tick(make_sim(5, 70.0, has_vehicle=False), state)
    assert state.combo is None
    assert app.mock_db.calls == []