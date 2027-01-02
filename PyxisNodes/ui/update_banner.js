/*
 * Pyxis Effector - Plugin for Aegisub
 * Copyright (C) 2026 @mandholine, @effector2, @pholguinc
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation version 3.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program. If not, see <https://www.gnu.org/licenses/>.
 * For any question you can visit: https://discord.gg/fsxRESeQZN
 */

/*
 * Non-modal notice for new releases. Nothing is downloaded or installed until the
 * user presses a button. Text coming from the backend or GitHub is only ever set
 * through textContent.
 */
(function (window) {
    "use strict";

    var info = null;
    var state = { phase: "idle", progress: 0, error: null };
    var banner = null;

    function api() { return window.PyxisApiClient; }

    function element(tag, text) {
        var node = document.createElement(tag);
        if (text) node.textContent = text;
        return node;
    }

    function button(key, onClick, primary) {
        var node = element("button", window.t(key));
        node.type = "button";
        node.dataset.key = key;
        if (primary) node.className = "is-primary";
        node.addEventListener("click", onClick);
        return node;
    }

    function close() {
        if (banner) banner.remove();
        banner = null;
    }

    function message() {
        if (state.phase === "downloading") return window.t("update.downloading", { progress: state.progress });
        if (state.phase === "error") return window.t("update.error", { error: state.error });
        if (state.phase !== "idle") return window.t("update." + state.phase);
        var last = info.last_result;
        if (last && last.ok) return window.t("update.done", { version: last.version });
        if (last) return window.t("update.error", { error: last.error });
        return window.t("update.available", { latest: info.latest, current: info.current });
    }

    function render() {
        if (!info) return;
        if (!banner) {
            banner = element("section");
            banner.className = "pyxis-update-banner";
            var status = element("p");
            status.setAttribute("role", "status");
            var bar = element("progress");
            bar.max = 100;
            var actions = element("div");
            actions.className = "pyxis-update-actions";
            banner.append(status, bar, actions);
            banner.addEventListener("keydown", function (event) {
                if (event.key !== "Escape") return;
                event.stopPropagation();
                close();
            });
            document.body.appendChild(banner);
        }
        banner.setAttribute("aria-label", window.t("update.region"));

        var text = message();
        var line = banner.querySelector("p");
        // Percent ticks stay on the progress bar so screen readers are not flooded.
        line.setAttribute("aria-live", state.phase === "downloading" ? "off" : "polite");
        if (line.textContent !== text) line.textContent = text;

        var bar = banner.querySelector("progress");
        bar.hidden = state.phase !== "downloading";
        bar.value = state.progress;
        bar.setAttribute("aria-label", window.t("update.region"));

        var buttons = [];
        var offering = state.phase === "error" || (state.phase === "idle" && !(info.last_result && info.last_result.ok));
        if (info.available && offering) {
            buttons.push(button(state.phase === "error" ? "update.retry" : "update.update", download, true));
        }
        if (state.phase === "ready") buttons.push(button("update.install", install, true));
        if (info.notes_url && state.phase !== "installing") {
            buttons.push(button("update.notes", function () { api().shell.openExternalUrl(info.notes_url); }));
        }
        if (state.phase !== "installing") buttons.push(button("update.dismiss", close));

        var actions = banner.querySelector(".pyxis-update-actions");
        var signature = buttons.map(function (b) { return b.dataset.key + b.textContent; }).join("|");
        if (actions.dataset.signature === signature) return;
        var hadFocus = banner.contains(document.activeElement);
        actions.dataset.signature = signature;
        actions.replaceChildren.apply(actions, buttons);
        // Keep keyboard focus inside the notice when its buttons change.
        if (hadFocus && buttons.length) buttons[0].focus();
    }

    function show(next) {
        state = next;
        // A dismissed notice only comes back when there is something to act on.
        if (banner || state.phase === "ready" || state.phase === "error") render();
    }

    function fail(error) {
        show({ phase: "error", progress: 0, error: String((error && error.message) || error) });
    }

    function poll() {
        api().update.status().then(function (next) {
            show(next);
            if (next.phase === "downloading" || next.phase === "extracting") setTimeout(poll, 700);
        }).catch(fail);
    }

    function download() {
        show({ phase: "downloading", progress: 0, error: null });
        api().update.download().then(poll).catch(fail);
    }

    function install() {
        if (typeof window.__pyxis_save_session_now === "function") window.__pyxis_save_session_now();
        show({ phase: "installing", progress: 100, error: null });
        api().update.install().then(function (result) {
            if (!result.ok) fail(result.error);
        }).catch(fail);
    }

    window.addEventListener("pyxis:languageChanged", function () { if (banner) render(); });

    api().ready(function () {
        // Fire and forget: offline or rate-limited checks stay silent.
        api().update.check().then(function (result) {
            if (!result.enabled || !(result.available || result.last_result)) return;
            info = result;
            render();
        }).catch(function () {});
    });
})(window);
