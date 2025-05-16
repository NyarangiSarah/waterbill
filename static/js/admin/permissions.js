/**
 * @method updateUserPermissions
 * @description Updates the user permissions
 * @param {Element} el - The button clicked to submit this form
 * @returns {void}
 */
const updateUserPermissions = (el, user_id) => {
  const form = $('#user-permissions-form');
  const data = form.serializeArray();

  if (validData(data, form)) {
    const initial_text = $(el).html();
    $(el).text('Updating privileges ...').prop('disabled', true).addClass('disabled');

    const url = `/api/users/${user_id}/privileges`
    sendRequest(url, data, 'POST').then((message) => {
      showNotification('success', message, 10);
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      setTimeout(() => window.location.reload(), 1000);
    }).catch((message) => {
      $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
      showNotification('error', message, 10);
    });
  }
}
