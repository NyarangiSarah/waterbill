$(document).ready(function ($) {
  $(".open-p2p-modal").click(function () {
    // window.location.href = $(this).data("href");
    $("#p2p-modal").toggleClass("modal-hidden");
  });
});

// P2P date config
const promise_to_pay_date_config = {
  dateFormat: 'd/m/Y',
  minDate: "today",
  maxDate: new Date().fp_incr?.(30), // 30 days from now
}

$('#p2p-date-picker input').flatpickr?.(promise_to_pay_date_config);
