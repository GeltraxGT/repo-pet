/* Repo Pet home.
   Loads ../data/state.json + ../data/history.json (refreshed daily by
   GitHub Actions from the real GitHub API) and renders Pip's stats,
   health history chart and feeding log.  Vanilla JS, no external
   resources.  All state-derived text goes through textContent or
   escapeHtml — the feeding log labels come from public events and are
   never trusted as markup. */
(function () {
  "use strict";

  var STAGES = ["egg", "hatchling", "juvenile", "adult", "elder", "legendary"];
  var STAGE_XP = {
    egg: 0, hatchling: 50, juvenile: 250,
    adult: 1000, elder: 3000, legendary: 8000
  };
  var MOOD_NOTES = {
    thriving: "well fed and bouncing",
    content: "fed and comfortable",
    hungry: "could use a commit or two",
    sleeping: "quiet for a few days — resting"
  };
  var KIND_LABELS = {
    commit: "Commit",
    merged_pr: "Merged PR",
    closed_issue: "Closed issue",
    review: "Review"
  };

  var numberFormat = new Intl.NumberFormat("en-US");
  var dateFormat = new Intl.DateTimeFormat("en-GB", {
    day: "numeric", month: "short", year: "numeric", timeZone: "UTC"
  });
  var dateTimeFormat = new Intl.DateTimeFormat("en-GB", {
    day: "numeric", month: "short", year: "numeric",
    hour: "2-digit", minute: "2-digit", timeZone: "UTC"
  });

  function $(id) { return document.getElementById(id); }
  function stat(name) {
    return document.querySelector('[data-stat="' + name + '"]');
  }
  function fmt(value) {
    return typeof value === "number" && isFinite(value)
      ? numberFormat.format(value)
      : "—";
  }
  function escapeHtml(text) {
    return String(text)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
  function parseDate(value) {
    if (!value) return null;
    var text = String(value);
    if (/^\d{4}-\d{2}-\d{2}$/.test(text)) text += "T00:00:00Z";
    var date = new Date(text);
    return isNaN(date.getTime()) ? null : date;
  }
  function formatDate(value) {
    var date = parseDate(value);
    return date ? dateFormat.format(date) : String(value || "—");
  }

  /* ---------------------------------------------------------- state */

  function healthBand(health) {
    if (health >= 80) return { band: "high", note: "thriving range (80+)" };
    if (health >= 50) return { band: "mid", note: "content range (50–79)" };
    return { band: "low", note: "hungry range (below 50)" };
  }

  function factList(element, facts) {
    element.textContent = "";
    facts.forEach(function (fact) {
      var li = document.createElement("li");
      var label = document.createElement("span");
      label.textContent = fact[0];
      var value = document.createElement("span");
      value.className = "fact-value";
      value.textContent = fact[1];
      li.appendChild(label);
      li.appendChild(value);
      element.appendChild(li);
    });
  }

  function renderState(state) {
    var pet = state.pet;
    var recent = state.recent || {};
    var totals = state.totals || {};
    var stageIndex = typeof pet.stage_index === "number"
      ? pet.stage_index
      : STAGES.indexOf(pet.stage);
    var health = Math.max(0, Math.min(100, Math.round(pet.health || 0)));
    var band = healthBand(health);

    var summary = "Pip is a" + (/^[aeiou]/.test(pet.stage) ? "n " : " ") +
      pet.stage + " (level " + pet.level + "), feeling " + pet.mood +
      ", with " + health + " of 100 health.";
    $("pet-img").alt = summary;
    $("hero-caption").textContent = summary;
    $("status").textContent = "Pip loaded. " + summary;

    var generated = $("generated");
    var refreshed = parseDate(state.generated_at);
    generated.textContent =
      (state.username ? "Fed by @" + state.username + "'s real activity" : "") +
      (refreshed
        ? (state.username ? " · " : "") +
          "last refreshed " + dateTimeFormat.format(refreshed) + " UTC"
        : "");
    generated.hidden = !generated.textContent;

    stat("stage").textContent = pet.stage;
    stat("stage-note").textContent = stageIndex >= 0
      ? "stage " + (stageIndex + 1) + " of " + STAGES.length
      : "";
    stat("level").textContent = fmt(pet.level);
    stat("health").textContent = String(health);
    stat("health-note").textContent = band.note;
    var healthFill = $("health-fill");
    healthFill.style.width = health + "%";
    healthFill.setAttribute("data-band", band.band);
    var healthMeter = $("health-meter");
    healthMeter.setAttribute("aria-valuenow", String(health));
    healthMeter.setAttribute(
      "aria-valuetext", health + " of 100, " + band.note
    );

    stat("mood").textContent = pet.mood;
    stat("mood-note").textContent = MOOD_NOTES[pet.mood] || "";
    $("mood-dot").setAttribute("data-mood", pet.mood);

    stat("xp").textContent = fmt(pet.xp);
    var xpNote, xpPercent;
    if (pet.xp_next_stage === null || pet.xp_next_stage === undefined) {
      xpPercent = 100;
      xpNote = "final stage reached";
    } else {
      var floor = STAGE_XP[pet.stage] || 0;
      var span = Math.max(1, pet.xp_next_stage - floor);
      xpPercent = Math.max(
        0, Math.min(100, ((pet.xp - floor) / span) * 100)
      );
      var nextStage = STAGES[stageIndex + 1] || "the next stage";
      xpNote = fmt(pet.xp) + " / " + fmt(pet.xp_next_stage) +
        " XP to evolve into " + nextStage;
    }
    stat("xp-note").textContent = xpNote;
    $("xp-fill").style.width = xpPercent + "%";
    var xpMeter = $("xp-meter");
    xpMeter.setAttribute("aria-valuenow", String(Math.round(xpPercent)));
    xpMeter.setAttribute("aria-valuetext", xpNote);

    factList($("recent-list"), [
      ["Commits, last 7 days", fmt(recent.commits_7d)],
      ["Commits, last 28 days", fmt(recent.commits_28d)],
      ["Active days, last 28", fmt(recent.active_days_28d) + " of 28"],
      ["Last active", recent.last_active_date
        ? formatDate(recent.last_active_date)
        : "no recent activity recorded"],
      ["Days since active", fmt(recent.days_since_active)]
    ]);
    factList($("totals-list"), [
      ["Commits", fmt(totals.commits_12m)],
      ["Pull requests merged", fmt(totals.pull_requests_merged_12m)],
      ["Pull requests opened", fmt(totals.pull_requests_opened_12m)],
      ["Reviews", fmt(totals.reviews_12m)],
      ["Issues closed", fmt(totals.issues_closed_12m)],
      ["Issues opened", fmt(totals.issues_opened_12m)],
      ["Total contributions", fmt(totals.contributions_12m)]
    ]);

    renderFeeding(state.feeding_log);
  }

  function renderFeeding(log) {
    var list = $("feeding-list");
    list.textContent = "";
    if (!Array.isArray(log) || log.length === 0) {
      var empty = document.createElement("li");
      empty.className = "muted";
      empty.textContent =
        "No recent public events yet — Pip is waiting for the next commit.";
      list.appendChild(empty);
      return;
    }
    log.forEach(function (entry) {
      var li = document.createElement("li");

      var chip = document.createElement("span");
      chip.className = "kind-chip";
      chip.setAttribute("data-kind", entry.kind || "");
      chip.textContent = KIND_LABELS[entry.kind] ||
        String(entry.kind || "event").replace(/_/g, " ");
      li.appendChild(chip);

      var label = document.createElement("span");
      label.className = "feeding-label";
      label.textContent = entry.label || "";
      if (entry.count && entry.count > 1) {
        label.textContent += " ×" + entry.count;
      }
      li.appendChild(label);

      var date = document.createElement("span");
      date.className = "feeding-date";
      date.textContent = formatDate(entry.date);
      li.appendChild(date);

      list.appendChild(li);
    });
  }

  /* -------------------------------------------------------- history */

  function renderHistory(history) {
    var summary = $("history-summary");
    var chart = $("history-chart");
    var tableWrap = $("history-table-wrap");
    chart.textContent = "";
    tableWrap.textContent = "";

    if (!Array.isArray(history) || history.length === 0) {
      summary.textContent =
        "No history recorded yet — the first daily refresh will " +
        "start Pip's chart.";
      chart.innerHTML =
        '<div class="empty-state">Health history will appear here ' +
        "once a day of state has been recorded.</div>";
      return;
    }

    var points = history.filter(function (entry) {
      return entry && typeof entry.health === "number";
    });
    if (points.length === 0) {
      summary.textContent = "History is present but has no health data.";
      chart.innerHTML =
        '<div class="empty-state">No health data to chart yet.</div>';
      return;
    }

    var healths = points.map(function (entry) { return entry.health; });
    var latest = points[points.length - 1];
    var summaryText =
      "Health over " + points.length +
      (points.length === 1 ? " recorded day" : " recorded days") +
      " (" + formatDate(points[0].date) + " to " +
      formatDate(latest.date) + "): ranged from " +
      Math.min.apply(null, healths) + " to " +
      Math.max.apply(null, healths) + ", latest " + latest.health +
      " of 100" +
      (latest.mood ? ", mood " + latest.mood : "") + ".";
    summary.textContent = summaryText;

    var width = 720, height = 260;
    var padL = 38, padR = 18, padT = 18, padB = 36;
    var plotW = width - padL - padR;
    var plotH = height - padT - padB;
    function xAt(i) {
      return points.length === 1
        ? padL + plotW / 2
        : padL + (i / (points.length - 1)) * plotW;
    }
    function yAt(health) {
      var clamped = Math.max(0, Math.min(100, health));
      return padT + (1 - clamped / 100) * plotH;
    }

    var svg = [];
    svg.push(
      '<svg viewBox="0 0 ' + width + " " + height +
      '" aria-hidden="true" focusable="false">'
    );
    [0, 50, 100].forEach(function (value) {
      var y = yAt(value).toFixed(1);
      svg.push(
        '<line class="grid-line" x1="' + padL + '" y1="' + y +
        '" x2="' + (width - padR) + '" y2="' + y + '"/>'
      );
      svg.push(
        '<text class="axis-label" x="' + (padL - 8) + '" y="' +
        (Number(y) + 4) + '" text-anchor="end">' + value + "</text>"
      );
    });

    if (points.length > 1) {
      var line = points.map(function (entry, i) {
        return xAt(i).toFixed(1) + "," + yAt(entry.health).toFixed(1);
      }).join(" ");
      svg.push(
        '<polygon class="health-area" points="' +
        padL + "," + yAt(0).toFixed(1) + " " + line + " " +
        (width - padR) + "," + yAt(0).toFixed(1) + '"/>'
      );
      svg.push('<polyline class="health-line" points="' + line + '"/>');
    }

    var radius = points.length > 90 ? 2 : 3.5;
    points.forEach(function (entry, i) {
      var isLatest = i === points.length - 1;
      var title = formatDate(entry.date) + ": health " + entry.health +
        " of 100" +
        (entry.stage ? ", " + entry.stage : "") +
        (entry.mood ? ", " + entry.mood : "") +
        (typeof entry.xp === "number" ? ", " + fmt(entry.xp) + " XP" : "");
      svg.push(
        '<circle class="health-dot" cx="' + xAt(i).toFixed(1) +
        '" cy="' + yAt(entry.health).toFixed(1) + '" r="' +
        (isLatest ? radius + 2 : radius) + '"><title>' +
        escapeHtml(title) + "</title></circle>"
      );
    });

    svg.push(
      '<text class="axis-label" x="' + padL + '" y="' +
      (height - 12) + '">' + escapeHtml(formatDate(points[0].date)) +
      "</text>"
    );
    if (points.length > 1) {
      svg.push(
        '<text class="axis-label" x="' + (width - padR) + '" y="' +
        (height - 12) + '" text-anchor="end">' +
        escapeHtml(formatDate(latest.date)) + "</text>"
      );
    }
    svg.push("</svg>");

    chart.setAttribute("tabindex", "0");
    chart.setAttribute("role", "img");
    chart.setAttribute("aria-label", summaryText);
    chart.innerHTML = svg.join("");

    /* The same data as a table for anyone the chart does not serve. */
    var recentPoints = points.slice(-30);
    var table = document.createElement("table");
    var caption = document.createElement("caption");
    caption.textContent =
      "Health history data (most recent " + recentPoints.length +
      " recorded days)";
    table.appendChild(caption);
    var head = document.createElement("tr");
    ["Date", "Health", "XP", "Stage", "Mood"].forEach(function (text) {
      var th = document.createElement("th");
      th.scope = "col";
      th.textContent = text;
      head.appendChild(th);
    });
    table.appendChild(head);
    recentPoints.forEach(function (entry) {
      var row = document.createElement("tr");
      [
        formatDate(entry.date),
        entry.health + " of 100",
        fmt(entry.xp),
        entry.stage || "—",
        entry.mood || "—"
      ].forEach(function (text) {
        var td = document.createElement("td");
        td.textContent = text;
        row.appendChild(td);
      });
      table.appendChild(row);
    });
    tableWrap.appendChild(table);
  }

  function renderHistoryError() {
    $("history-summary").textContent =
      "Health history could not be loaded (../data/history.json). " +
      "Pip's current stats above are unaffected.";
    $("history-chart").innerHTML =
      '<div class="empty-state">History unavailable right now.</div>';
  }

  /* --------------------------------------------------------- loading */

  function fetchJson(path) {
    return fetch(path, { cache: "no-cache" }).then(function (response) {
      if (!response.ok) {
        throw new Error(path + " returned HTTP " + response.status);
      }
      return response.json();
    });
  }

  function showError(message) {
    $("pet-home").hidden = true;
    var card = $("error-card");
    card.hidden = false;
    $("error-message").textContent = message;
    $("status").textContent = "Pip could not be loaded. " + message;
    $("main").setAttribute("aria-busy", "false");
  }

  function load() {
    $("main").setAttribute("aria-busy", "true");
    $("error-card").hidden = true;
    $("pet-home").hidden = false;

    var statePromise = fetchJson("../data/state.json");
    var historyPromise = fetchJson("../data/history.json");

    historyPromise.then(renderHistory, renderHistoryError);

    statePromise.then(function (state) {
      if (!state || !state.pet || !state.pet.stage || !state.pet.mood) {
        throw new Error(
          "The state file loaded but is missing Pip's stage/mood data."
        );
      }
      renderState(state);
      $("main").setAttribute("aria-busy", "false");
    }).catch(function (error) {
      showError(
        "The pet state could not be loaded (" + error.message +
        "), so there is nothing honest to show yet."
      );
    });
  }

  /* Hero image: keep the skeleton until the SVG actually arrives. */
  (function watchHeroImage() {
    var img = $("pet-img");
    var media = $("hero-media");
    function loaded() {
      var skeleton = media.querySelector(".skeleton");
      if (skeleton) skeleton.remove();
    }
    function failed() {
      media.innerHTML =
        '<div class="empty-state">Pip\'s portrait ' +
        "(../assets/pet.svg) has not been generated yet — the first " +
        "daily refresh will draw it.</div>";
    }
    if (img.complete) {
      if (img.naturalWidth > 0) loaded(); else failed();
    } else {
      img.addEventListener("load", loaded);
      img.addEventListener("error", failed);
    }
  })();

  $("retry-button").addEventListener("click", load);

  $("copy-button").addEventListener("click", function () {
    var snippet = $("embed-snippet").textContent;
    var status = $("copy-status");
    function done() { status.textContent = "Copied."; }
    function failed() {
      status.textContent =
        "Copy failed — select the snippet above and copy it manually.";
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(snippet).then(done, failed);
    } else {
      failed();
    }
  });

  load();
})();
