from sahay.obs.metrics import inflight_emf_line


def test_i2_metrics_port_not_publicly_routed() -> None:
    from pathlib import Path
    source = Path("../infra/terraform/services.tf").read_text()
    assert 'path_pattern' not in source or '"/metrics"' not in source
    assert 'Depends(auth.ops)' in Path("sahay/api/status_routes.py").read_text()


def test_i2_metrics_endpoint_has_expected_series() -> None:
    from sahay.obs.metrics import IN_FLIGHT

    assert IN_FLIGHT._name == "sahay_inflight_turns"


def test_i2_inflight_metric_emitted_as_emf_line() -> None:
    line = inflight_emf_line(3, service="api")
    assert '"Name":"InFlightTurnsPerTask"' in line
    assert '"ServiceName":"api"' in line
    assert '"InFlightTurnsPerTask":3' in line
