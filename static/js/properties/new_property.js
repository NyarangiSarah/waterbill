/**
 * @method submitProperty
 * @description Create a new property in the database and in UI
 * @param {object} el - The element that triggered the event
 * @returns {void}
 */
const submitProperty = (el) => {
    const form = $('#property-creation-form');
    const formData = new FormData(form[0]);
    const initial_el_text = $(el).text();

    console.log('JS Method Called')

    if (validData(form.serializeArray(), form)) {
        $(el).text('Creating...').prop('disabled', true).addClass('disabled');

        $.ajax({
            url: '/api/properties/save',
            method: 'POST',
            data: formData,
            processData: false,
            contentType: false,
            success: (data) => {
                $(el).text(initial_el_text).prop('disabled', false).removeClass('disabled');
                if (data.success) {
                    showNotification('success', data['message']);
                    setTimeout(() => {
                        window.location.reload();
                    }, 1000);
                } else {
                    showNotification('error', data.error);
                }
            },
            error: (err) => {
                $(el).text(initial_el_text).prop('disabled', false).removeClass('disabled');
                if (err.status === 400) {
                    showNotification('error', "A Property with that name already exists");
                } else {
                    showNotification('error', 'Something went wrong');
                }
            }
        });
    }
}