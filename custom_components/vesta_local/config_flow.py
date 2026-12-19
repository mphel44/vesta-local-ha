"""Config flow for Vesta/Climax Local integration."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)

from .client import (
    VestaAuthenticationError,
    VestaConnectionError,
    VestaLocalClient,
)
from .const import (
    CONF_SCAN_INTERVAL,
    CONF_USE_SSL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    INTEGRATION_TITLE,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_USERNAME): str,
        vol.Required(CONF_PASSWORD): str,
        vol.Optional(CONF_USE_SSL, default=False): bool,
    }
)

REAUTH_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_USERNAME): str,
        vol.Required(CONF_PASSWORD): str,
    }
)

ZEROCONF_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_USERNAME): str,
        vol.Required(CONF_PASSWORD): str,
        vol.Optional(CONF_USE_SSL, default=False): bool,
    }
)


class VestaLocalConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Vesta/Climax Local.

    This config flow handles initial setup and re-authentication for the
    Vesta/Climax local integration.
    """

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._host: str | None = None
        self._reauth_entry: ConfigEntry | None = None
        self._discovered_host: str | None = None
        self._discovered_name: str | None = None

    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> ConfigFlowResult:
        """Handle zeroconf discovery.

        This step is triggered when a Vesta/Climax panel is discovered
        via mDNS/Zeroconf on the local network.
        """
        host = discovery_info.host
        name = discovery_info.name.removesuffix("._http._tcp.local.")

        _LOGGER.debug("Discovered Vesta/Climax panel: %s at %s", name, host)

        # Check if this device is already configured
        await self.async_set_unique_id(host)
        self._abort_if_unique_id_configured()

        # Store discovered info for the confirmation step
        self._discovered_host = host
        self._discovered_name = name

        # Set the title for the discovery notification
        self.context["title_placeholders"] = {"name": name, "host": host}

        return await self.async_step_zeroconf_confirm()

    async def async_step_zeroconf_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle zeroconf discovery confirmation.

        This step collects credentials after a device is discovered.
        """
        errors: dict[str, str] = {}

        if user_input is not None:
            assert self._discovered_host is not None

            username = user_input[CONF_USERNAME]
            password = user_input[CONF_PASSWORD]
            use_ssl = user_input.get(CONF_USE_SSL, False)

            error = await self._test_connection(
                self._discovered_host, username, password, use_ssl
            )
            if error:
                errors["base"] = error
            else:
                return self.async_create_entry(
                    title=f"{INTEGRATION_TITLE} ({self._discovered_name or self._discovered_host})",
                    data={
                        CONF_HOST: self._discovered_host,
                        CONF_USERNAME: username,
                        CONF_PASSWORD: password,
                        CONF_USE_SSL: use_ssl,
                    },
                )

        return self.async_show_form(
            step_id="zeroconf_confirm",
            data_schema=ZEROCONF_SCHEMA,
            errors=errors,
            description_placeholders={
                "name": self._discovered_name or "Vesta/Climax Panel",
                "host": self._discovered_host or "",
            },
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step.

        This step collects the host, username, and password from the user.
        """
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            username = user_input[CONF_USERNAME]
            password = user_input[CONF_PASSWORD]
            use_ssl = user_input.get(CONF_USE_SSL, False)

            # Check for duplicate entries. raise_on_progress=False lets a
            # user-initiated flow proceed when a zeroconf discovery flow for
            # the same panel is still pending confirmation -- otherwise the
            # manual "Add integration" path aborts with already_in_progress.
            # Home Assistant drops the duplicate discovery flow once the entry
            # is created.
            await self.async_set_unique_id(host, raise_on_progress=False)
            self._abort_if_unique_id_configured()

            # Test connection
            error = await self._test_connection(host, username, password, use_ssl)
            if error:
                errors["base"] = error
            else:
                return self.async_create_entry(
                    title=f"{INTEGRATION_TITLE} ({host})",
                    data={
                        CONF_HOST: host,
                        CONF_USERNAME: username,
                        CONF_PASSWORD: password,
                        CONF_USE_SSL: use_ssl,
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=DATA_SCHEMA,
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle reconfiguration, e.g. when the panel's IP address changes."""
        reconfigure_entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            username = user_input[CONF_USERNAME]
            password = user_input[CONF_PASSWORD]
            use_ssl = user_input.get(CONF_USE_SSL, False)

            # Unlike _abort_if_unique_id_configured, this excludes the entry
            # being reconfigured, so saving without changing the host does
            # not abort as already_configured; it still rejects a host
            # already claimed by a *different* entry.
            self._async_abort_entries_match({CONF_HOST: host})

            error = await self._test_connection(host, username, password, use_ssl)
            if error:
                errors["base"] = error
            else:
                return self.async_update_reload_and_abort(
                    reconfigure_entry,
                    unique_id=host,
                    title=f"{INTEGRATION_TITLE} ({host})",
                    data={
                        CONF_HOST: host,
                        CONF_USERNAME: username,
                        CONF_PASSWORD: password,
                        CONF_USE_SSL: use_ssl,
                    },
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                DATA_SCHEMA, reconfigure_entry.data
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> ConfigFlowResult:
        """Handle re-authentication.

        This step is triggered when authentication fails for an existing entry.
        """
        self._reauth_entry = self.hass.config_entries.async_get_entry(
            self.context["entry_id"]
        )
        self._host = entry_data[CONF_HOST]
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle re-authentication confirmation.

        This step collects new credentials for an existing entry.
        """
        errors: dict[str, str] = {}

        if user_input is not None:
            assert self._host is not None
            assert self._reauth_entry is not None

            username = user_input[CONF_USERNAME]
            password = user_input[CONF_PASSWORD]
            # Keep the existing use_ssl setting
            use_ssl = self._reauth_entry.data.get(CONF_USE_SSL, False)

            error = await self._test_connection(self._host, username, password, use_ssl)
            if error:
                errors["base"] = error
            else:
                # Update the existing entry with new credentials
                self.hass.config_entries.async_update_entry(
                    self._reauth_entry,
                    data={
                        CONF_HOST: self._host,
                        CONF_USERNAME: username,
                        CONF_PASSWORD: password,
                        CONF_USE_SSL: use_ssl,
                    },
                )
                await self.hass.config_entries.async_reload(
                    self._reauth_entry.entry_id
                )
                return self.async_abort(reason="reauth_successful")

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=self.add_suggested_values_to_schema(
                REAUTH_SCHEMA,
                {CONF_USERNAME: self._reauth_entry.data.get(CONF_USERNAME, "")}
                if self._reauth_entry
                else {},
            ),
            errors=errors,
            description_placeholders={"host": self._host},
        )

    async def _test_connection(
        self, host: str, username: str, password: str, use_ssl: bool = False
    ) -> str | None:
        """Test the connection to the panel.

        Args:
            host: The hostname or IP address.
            username: The username.
            password: The password.
            use_ssl: Whether to use HTTPS.

        Returns:
            Error string if connection fails, None if successful.
        """
        client = VestaLocalClient(
            host=host,
            username=username,
            password=password,
            verify_ssl=False,
            use_ssl=use_ssl,
        )

        try:
            await client.authenticate()
            return None

        except VestaAuthenticationError:
            _LOGGER.warning("Authentication failed for %s", host)
            return "invalid_auth"

        except VestaConnectionError as err:
            _LOGGER.warning("Connection failed for %s: %s", host, err)
            return "cannot_connect"

        except Exception as err:
            _LOGGER.exception("Unexpected error connecting to %s: %s", host, err)
            return "unknown"

        finally:
            await client.close()

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> VestaLocalOptionsFlow:
        """Get the options flow for this handler."""
        return VestaLocalOptionsFlow()


class VestaLocalOptionsFlow(OptionsFlow):
    """Handle options flow for Vesta/Climax Local.

    This allows users to reconfigure credentials and SSL after initial setup.
    """

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the options flow init step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            host = self.config_entry.data[CONF_HOST]
            username = user_input[CONF_USERNAME]
            password = user_input[CONF_PASSWORD]
            use_ssl = user_input.get(CONF_USE_SSL, False)
            # The number selector hands back a float.
            scan_interval = int(
                user_input.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            )

            # Test connection with new credentials
            client = VestaLocalClient(
                host=host,
                username=username,
                password=password,
                verify_ssl=False,
                use_ssl=use_ssl,
            )
            try:
                await client.authenticate()
            except VestaAuthenticationError:
                errors["base"] = "invalid_auth"
            except VestaConnectionError:
                errors["base"] = "cannot_connect"
            except Exception:
                errors["base"] = "unknown"
            finally:
                await client.close()

            if not errors:
                options = {CONF_SCAN_INTERVAL: scan_interval}
                # Credentials live in data, the interval in options. Both are
                # written before the reload so the new coordinator is built
                # with the new interval -- async_create_entry only persists
                # the options afterwards.
                self.hass.config_entries.async_update_entry(
                    self.config_entry,
                    data={
                        CONF_HOST: host,
                        CONF_USERNAME: username,
                        CONF_PASSWORD: password,
                        CONF_USE_SSL: use_ssl,
                    },
                    options=options,
                )
                await self.hass.config_entries.async_reload(
                    self.config_entry.entry_id
                )
                return self.async_create_entry(title="", data=options)

        # Pre-fill with current values
        current = self.config_entry.data
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_USERNAME, default=current.get(CONF_USERNAME, "")
                ): str,
                vol.Required(
                    CONF_PASSWORD, default=current.get(CONF_PASSWORD, "")
                ): str,
                vol.Optional(
                    CONF_USE_SSL, default=current.get(CONF_USE_SSL, False)
                ): bool,
                vol.Optional(
                    CONF_SCAN_INTERVAL,
                    default=self.config_entry.options.get(
                        CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
                    ),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=MIN_SCAN_INTERVAL,
                        max=MAX_SCAN_INTERVAL,
                        step=1,
                        mode=NumberSelectorMode.BOX,
                        unit_of_measurement="seconds",
                    )
                ),
            }
        )

        return self.async_show_form(
            step_id="init",
            data_schema=schema,
            errors=errors,
        )
