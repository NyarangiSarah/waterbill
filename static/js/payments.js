/**
 * @method changeSection
 * @description Changes the sections of the payment form methods
 * @param {String} section_id The section to change to
 * @returns {void}
 */
const changePaymentMethod = (section_id) => {
  $('.payment-form').first().attr('id', section_id);
  const amount_div = $('#receipt-overview');

  if (section_id === 'cash') {
    if (!$(amount_div).hasClass('hide')) {
      $(amount_div).addClass('hide');
    }
    return;
  }
  $(amount_div).removeClass('hide');
}
