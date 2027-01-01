/* PawCare Member 3: CSP-safe interactive behavior (no inline scripts or handlers) */
document.addEventListener("DOMContentLoaded", function () {
  // 1. Confirmation prompts for delete / mark-paid forms
  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      var message = form.getAttribute("data-confirm");
      if (message && !window.confirm(message)) {
        event.preventDefault();
      }
    });
  });

  // 2. Medical Record form: toggle vaccination update fields & prefill selected pet's vaccination info
  var vaccToggle = document.getElementById("update_vaccination");
  var vaccFields = document.getElementById("vaccination_fields");
  var petSelect = document.getElementById("pet_id");
  var vaccStatus = document.getElementById("vaccination_status");
  var vaccExpiry = document.getElementById("vaccination_expiry_date");

  function syncVaccVisibility() {
    if (!vaccToggle || !vaccFields) return;
    if (vaccToggle.checked) {
      vaccFields.classList.remove("m3-hidden");
    } else {
      vaccFields.classList.add("m3-hidden");
    }
  }

  function syncPetVaccDefaults() {
    if (!petSelect || !vaccStatus || !vaccExpiry) return;
    var opt = petSelect.options[petSelect.selectedIndex];
    if (!opt) return;
    var st = opt.getAttribute("data-vacc-status");
    var exp = opt.getAttribute("data-vacc-expiry");
    if (st) vaccStatus.value = st;
    vaccExpiry.value = exp || "";
  }

  if (vaccToggle) {
    vaccToggle.addEventListener("change", syncVaccVisibility);
    syncVaccVisibility();
  }
  if (petSelect) {
    petSelect.addEventListener("change", syncPetVaccDefaults);
    syncPetVaccDefaults();
  }

  // 3. Combined Invoice form: auto-fill fees & live RM total preview
  var bookingSelect = document.getElementById("booking_id");
  var recordSelect = document.getElementById("record_id");
  var clinicInput = document.getElementById("clinic_fee");
  var boardingInput = document.getElementById("boarding_fee");
  var totalDisplay = document.getElementById("invoice_total_preview");

  function updateInvoiceTotal() {
    if (!totalDisplay || !clinicInput || !boardingInput) return;
    var clinic = parseFloat(clinicInput.value);
    var boarding = parseFloat(boardingInput.value);
    if (isNaN(clinic) || clinic < 0) clinic = 0;
    if (isNaN(boarding) || boarding < 0) boarding = 0;
    totalDisplay.textContent = "RM " + (clinic + boarding).toFixed(2);
  }

  function filterRecordsForBooking() {
    if (!bookingSelect || !recordSelect) return;
    var selectedBooking = bookingSelect.options[bookingSelect.selectedIndex];
    var petId = selectedBooking ? selectedBooking.getAttribute("data-pet-id") : "";

    Array.from(recordSelect.options).forEach(function (opt) {
      if (!opt.value) {
        opt.hidden = false;
        opt.disabled = false;
        return;
      }
      var recPetId = opt.getAttribute("data-pet-id");
      var matches = !petId || recPetId === petId;
      opt.hidden = !matches;
      opt.disabled = !matches;
    });

    var currentRec = recordSelect.options[recordSelect.selectedIndex];
    if (currentRec && currentRec.disabled) {
      recordSelect.value = "";
      if (clinicInput) clinicInput.value = "0.00";
    }
  }

  if (bookingSelect) {
    bookingSelect.addEventListener("change", function () {
      var opt = bookingSelect.options[bookingSelect.selectedIndex];
      var suggested = opt ? opt.getAttribute("data-boarding-fee") : "0.00";
      if (boardingInput) boardingInput.value = suggested || "0.00";
      filterRecordsForBooking();
      updateInvoiceTotal();
    });
    // Initialize on page load if a booking is preselected
    var firstOpt = bookingSelect.options[bookingSelect.selectedIndex];
    if (firstOpt && firstOpt.value && boardingInput && !boardingInput.value) {
      boardingInput.value = firstOpt.getAttribute("data-boarding-fee") || "0.00";
    }
    filterRecordsForBooking();
  }

  if (recordSelect) {
    recordSelect.addEventListener("change", function () {
      var opt = recordSelect.options[recordSelect.selectedIndex];
      var fee = opt ? opt.getAttribute("data-treatment-fee") : "0.00";
      if (clinicInput) clinicInput.value = fee || "0.00";
      updateInvoiceTotal();
    });
  }

  if (clinicInput) clinicInput.addEventListener("input", updateInvoiceTotal);
  if (boardingInput) boardingInput.addEventListener("input", updateInvoiceTotal);
  updateInvoiceTotal();
});