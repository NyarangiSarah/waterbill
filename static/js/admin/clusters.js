/**
 * @method createCluster
 * @param {Object} el - DOM element being clicked
 * @returns {void}
 */
const createCluster = (el) => {
    const form = $('#new-cluster-form');
    const data = form.serializeArray();
    const initial_el_text = $(el).text();

    if (validData(data, form)) {
        $(el).text('Creating...').prop('disabled', true);

        $.ajax({
            url: '/api/clusters',
            method: 'POST',
            data,
            success: (data) => {
                $(el).text(initial_el_text).prop('disabled', false);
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
                $(el).text(initial_el_text).prop('disabled', false);
                if (err.status === 400) {
                    showNotification('error', "A cluster with that name already exists");
                } else {
                    showNotification('error', 'An error occurred while creating cluster');
                }
            }
        });
    }
}

/**
 * @method removeTrEntry
 * @description Removes the row from the table
 * @param {Object} el - The element that was clicked
 * @returns {void}
 */
const removeTrEntry = (el) => {
    // confirm removal
    const isConfirmed = confirm('Are you sure you want to remove this cluster? Deleting the cluster ' +
        'will delete all the branches associated with it. Change the cluster names of the branches' +
        ' if you want to keep the branches');

    if (isConfirmed === true) {
        const tr = $(el).parent().parent();
        const id = tr.data('id');
        $(el).parent().parent().remove();

        $(`#branches table tbody tr[data-cluster='${id}']`).remove();

        $.ajax({
            url: `/api/clusters/${id}`,
            method: 'DELETE',
            success: (data) => {
                if (data.success) {
                    showNotification('success', 'Cluster deleted successfully');
                } else {
                    showNotification('error', data.error);
                }
            },
            error: (err) => {
                showNotification('error', err.message);
            }
        });
    }
}

/**
 * @method openEditCluster
 * @description Opens the edit cluster modal
 * @param {Object} el - The element that was clicked
 * @returns {void}
 */
const openEditCluster = (el) => {
    const tr = $(el).parent().parent();
    const id = tr.data('id');
    const name = tr.data('name');
    const cm_name = tr.data('cm_name');
    const cm_phone = tr.data('phone');
    const cm_email = tr.data('cm_email');
    // const county = tr.data('county');
    const form = $('#edit-cluster-form');
    form.find('input[name="id"]').val(id);
    form.find('input[name="name"]').val(name);
    form.find('input[name="cm_name"]').val(cm_name);
    form.find('input[name="phone"]').val(cm_phone);
    form.find('input[name="cm_email"]').val(cm_email);
    // form.find('input[name="county"]').val(county);
    $('.cluster-heading-name').text(`${name}`);
    $('#edit-clusters-modal').toggleClass('modal-hidden');
}

/**
 * @method updateCluster
 * @description Updates the cluster in the database and the UI
 * return {void}
 */
const updateCluster = (el) => {
    const form = $('#edit-cluster-form');
    const data = form.serializeArray();
    const id = form.find('input[name="id"]').val();

    if (validData(data, form)) {
        const initial_el_text = $(el).html();
        $(el).html('Updating...').prop('disabled', true).addClass('disabled');
        $.ajax({
            url: `/api/clusters/${id}`,
            method: 'PUT',
            data,
            success: (data) => {
                $(el).html(initial_el_text).prop('disabled', false).removeClass('disabled');
                if (data.success) {
                    showNotification('success', 'Cluster updated successfully');
                    setTimeout(() => {
                        window.location.reload();
                    }, 1000);
                } else {
                    showNotification('error', data.error);
                }
            },
            error: (err) => {
                $(el).html(initial_el_text).prop('disabled', false).removeClass('disabled');
                showNotification('error', err.message);
            }
        });
    }
}


/**
 * @method generateClusterRow
 * @description Adds a generated cluster row to the table
 * @param {object} data - cluster object
 * @returns {void}
 */
const generateClusterRow = (data) => {
    $('#clusters-info-container .component-info').addClass('hide');
    $('#clusters .list').removeClass('hide');
    $('#clusters tbody').append(
        `<tr class="bordered"
              data-id="${data.id}"
              data-name="${data.name}"
              data-county="${data.county}"
          >
            <td>${data.name}</td>
            <td>${data.county}</td>
            <td>${data.branches.length}</td>
            <td><i class="fi fi-rs-edit" onclick="openEditCluster(this)"></i></td>
            <td><i class="fi fi-rs-trash" onclick="removeTrEntry(this)"></i></td>
          </tr>`
    );

    $("#new-branch-form select").append(`<option value="${data.id}">${data.name}</option>`);
    $("#edit-branch-form select").append(`<option value="${data.id}">${data.name}</option>`);
}
