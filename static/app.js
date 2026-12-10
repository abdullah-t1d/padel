// Padel Desk - progressive enhancements. Every feature also works without JavaScript;
// the server remains the single source of truth for validation and prices.
(function () {
  "use strict";

  // Confirmation before destructive actions (e.g. cancelling a booking).
  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (!window.confirm(form.getAttribute("data-confirm"))) {
        event.preventDefault();
      }
    });
  });

  // Disable submit buttons after the first click to avoid double submissions.
  document.querySelectorAll("form").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (event.defaultPrevented) { return; }
      form.querySelectorAll("button[type=submit]").forEach(function (button) {
        button.disabled = true;
      });
    });
  });

  // Live price preview using the server's pricing rules.
  var quoteForm = document.querySelector("form[data-quote]");
  if (!quoteForm) { return; }
  var total = quoteForm.querySelector("[data-quote-total]");
  var detail = quoteForm.querySelector("[data-quote-detail]");

  function pad(hour) { return (hour < 10 ? "0" : "") + hour + ":00"; }

  function refresh() {
    var court = quoteForm.elements.court_id.value;
    var start = quoteForm.elements.start_hour.value;
    var duration = quoteForm.elements.duration.value;
    if (!court || !start || !duration) { return; }
    var url = "/api/quote?court=" + encodeURIComponent(court) + "&start=" +
      encodeURIComponent(start) + "&duration=" + encodeURIComponent(duration);
    fetch(url).then(function (response) { return response.json(); }).then(function (data) {
      if (!data.ok) {
        total.textContent = "—";
        detail.textContent = data.error;
        return;
      }
      total.textContent = "SAR " + data.total.toLocaleString("en-US");
      detail.textContent = data.lines.map(function (line) {
        return pad(line.hour) + " " + (line.peak ? "peak" : "off-peak") + " SAR " + line.rate;
      }).join(" · ");
    }).catch(function () {
      detail.textContent = "Price preview unavailable; the price is calculated on submission.";
    });
  }

  ["court_id", "start_hour", "duration"].forEach(function (name) {
    quoteForm.elements[name].addEventListener("change", refresh);
  });
  refresh();
})();
