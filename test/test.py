import os
import shutil
from os.path import dirname, join
from subprocess import check_output

import pytest
import requests
from syncloudlib.integration.hosts import add_host_alias
from syncloudlib.integration.installer import local_install, wait_for_installer
from syncloudlib.http import wait_for_rest

DIR = dirname(__file__)
TMP_DIR = '/tmp/syncloud'


@pytest.fixture(scope="session")
def module_setup(request, device, data_dir, platform_data_dir, app_dir, artifact_dir, snap_data_dir):
    def module_teardown():
        platform_log_dir = join(artifact_dir, 'platform_log')
        os.mkdir(platform_log_dir)
        device.scp_from_device('{0}/log/*'.format(platform_data_dir), platform_log_dir)

        device.run_ssh('top -bn 1 -w 500 -c > {0}/top.log'.format(TMP_DIR), throw=False)
        device.run_ssh('ps auxfw > {0}/ps.log'.format(TMP_DIR), throw=False)
        device.run_ssh('netstat -nlp > {0}/netstat.log'.format(TMP_DIR), throw=False)
        device.run_ssh('journalctl > {0}/journalctl.log'.format(TMP_DIR), throw=False)
        device.run_ssh('cp /var/log/syslog {0}/syslog.log'.format(TMP_DIR), throw=False)
        device.run_ssh('cp /var/log/messages {0}/messages.log'.format(TMP_DIR), throw=False)
        device.run_ssh('ls -la /snap > {0}/snap.ls.log'.format(TMP_DIR), throw=False)
        device.run_ssh('ls -la {0}/ > {1}/app.ls.log'.format(app_dir, TMP_DIR), throw=False)
        device.run_ssh('ls -la {0}/ > {1}/data.ls.log'.format(data_dir, TMP_DIR), throw=False)
        device.run_ssh('ls -la {0}/web/ > {1}/web.ls.log'.format(app_dir, TMP_DIR), throw=False)
        device.run_ssh('ls -la {0}/log/ > {1}/log.ls.log'.format(data_dir, TMP_DIR), throw=False)
        device.run_ssh('ls -la {0}/ > {1}/snap.data.ls.log'.format(snap_data_dir, TMP_DIR), throw=False)
        device.run_ssh('ls -la {0}/data > {1}/snap.data.data.ls.log'.format(snap_data_dir, TMP_DIR), throw=False)
      
        app_log_dir = join(artifact_dir, 'log')
        os.mkdir(app_log_dir)
        device.scp_from_device('{0}/log/*.log'.format(data_dir), app_log_dir)
        device.scp_from_device('{0}/*'.format(TMP_DIR), app_log_dir)
        device.scp_from_device('{0}/config/*'.format(snap_data_dir), artifact_dir, throw=False)
        check_output('chmod -R a+r {0}'.format(artifact_dir), shell=True)

    request.addfinalizer(module_teardown)


def test_start(module_setup, device, app, domain, device_host):
    add_host_alias(app, device_host, domain)
    device.run_ssh('date', retries=100, throw=True)
    device.run_ssh('mkdir {0}'.format(TMP_DIR), throw=False)


@pytest.mark.flaky(retries=50, delay=10)
def test_activate_device(device):
    response = device.activate_custom()
    assert response.status_code == 200, response.text


def test_install(app_archive_path, device, device_host, device_session, device_password, domain):
    device.run_ssh('rm -f /.dockerenv')
    local_install(device_host, device_password, app_archive_path)
    wait_for_installer(device_session, domain)


def test_index(app_domain, device_session):
    wait_for_rest(device_session, 'https://{0}'.format(app_domain), 200)


def test_refresh(app_archive_path, device_host, device_session, device_password, domain):
    local_install(device_host, device_password, app_archive_path)
    wait_for_installer(device_session, domain)


def test_remove(device, app):
    response = device.app_remove(app)
    assert response.status_code == 200, response.text


def test_reinstall(app_archive_path, device_host, device_password):
    local_install(device_host, device_password, app_archive_path)

def test_matter_server_listens_on_unix_socket(device):
    device.run_ssh('journalctl -u snap.home-assistant.matter > {0}/matter.log'.format(TMP_DIR), throw=False)
    device.run_ssh('test -S /var/snap/home-assistant/current/matter.socket', retries=100)


def test_matter_server_opens_no_tcp_port(device):
    device.run_ssh("sh -c '! netstat -nltp | grep -q :5580'")


def test_matter_server_listening_logged(device):
    device.run_ssh("sh -c 'journalctl -u snap.home-assistant.matter | grep -q Webserver.listening.on.unix.socket'",
                   retries=10)


def test_matter_bluetooth_enabled(device):
    device.run_ssh("sh -c 'journalctl -u snap.home-assistant.matter | grep -q Bluetooth.enabled'",
                   retries=10)


def test_otbr_device_configurable_with_snap_set(device):
    device.run_ssh('snap set home-assistant otbr.device=/dev/ttyUSB-test')
    device.run_ssh("sh -c 'grep -q ttyUSB.test /var/snap/home-assistant/current/otbr/device'")
    device.run_ssh('snap unset home-assistant otbr.device')
    device.run_ssh("sh -c '! test -f /var/snap/home-assistant/current/otbr/device'")


def test_otbr_waits_for_radio(device):
    device.run_ssh('journalctl -u snap.home-assistant.otbr > {0}/otbr.log'.format(TMP_DIR), throw=False)
    device.run_ssh("sh -c 'journalctl -u snap.home-assistant.otbr | grep -q thread.radio.not.configured'",
                   retries=10)


def test_avahi_keeps_mdns_socket(device):
    device.run_ssh("sh -c 'pgrep -x avahi-daemon > /dev/null || exit 0; netstat -nlup | grep 5353 | grep -q avahi'")


HA_CONFIG = '/var/snap/home-assistant/current/ha.config'


def test_http_config_not_a_pending_trial(device):
    device.run_ssh("sh -c 'grep -q yaml_migration_done.:.true {0}/.storage/http'".format(HA_CONFIG),
                   retries=50)


def test_system_config_not_in_user_yaml(device):
    device.run_ssh("sh -c '! grep -q auth_providers {0}/configuration.yaml'".format(HA_CONFIG))
    device.run_ssh("sh -c '! grep -q use_x_forwarded_for {0}/configuration.yaml'".format(HA_CONFIG))
    device.run_ssh("sh -c '! grep -q ffmpeg_bin {0}/configuration.yaml'".format(HA_CONFIG))


def test_http_trusted_proxies_still_applied(device):
    device.run_ssh("sh -c 'grep -q 127.0.0.1/32 {0}/.storage/http'".format(HA_CONFIG))


def test_storage_change(device):
    device.run_ssh('snap run home-assistant.storage-change > {0}/storage-change.log'.format(TMP_DIR))


def test_access_change(device):
    device.run_ssh('snap run home-assistant.access-change > {0}/access-change.log'.format(TMP_DIR))


def test_custom_integration_requirements_importable(device):
    device.scp_to_device(join(DIR, 'custom_components'), HA_CONFIG, throw=True)
    device.run_ssh("sh -c 'grep -q ^deps_check: {0}/configuration.yaml || echo deps_check: >> {0}/configuration.yaml'".format(HA_CONFIG))
    device.run_ssh('snap restart home-assistant.server')
    try:
        device.run_ssh("timeout 600 sh -c 'until test -f {0}/deps_check.ok; do sleep 5; done'".format(HA_CONFIG))
    finally:
        device.run_ssh('cp {0}/home-assistant.log {1}/home-assistant.log'.format(HA_CONFIG, TMP_DIR), throw=False)
        device.run_ssh('find / -type d -name hass_web_proxy_lib > {0}/deps.find.log 2>/dev/null'.format(TMP_DIR), throw=False)
