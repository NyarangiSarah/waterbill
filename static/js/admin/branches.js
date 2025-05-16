// static>js>admin>branches.js

/**
 * @method createBranch
 * @description Create a new branch in the database and in UI
 * @param {object} el - The element that triggered the event
 * @returns {void}
 */
const createBranch = (el) => {
    const form = $('#new-branch-form');
    const data = form.serializeArray();
    const initial_el_text = $(el).text();

    if (validData(data, form, ['office_no', 'location'])) {
        $(el).text('Creating...').prop('disabled', true).addClass('disabled');

        $.ajax({
            url: '/api/branches',
            method: 'POST',
            data,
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
                    showNotification('error', "A branch with that name already exists");
                } else {
                    showNotification('error', 'Something went wrong');
                }
            }
        });
    }
}

/**
 * @method deleteBranch
 * @description Deletes a branch from the database and the UI
 * @param {object} el - The element that was clicked
 * @returns {void}
 */
const deleteBranch = (el) => {
    const isConfirmed = confirm('Are you sure you want to delete this branch? Deleting this branch' +
        ' will delete all the data associated with it. Including users, groups, etc. This action cannot be undone.');

    if (isConfirmed) {
        const tr = $(el).parent().parent();
        const id = tr.data('id');
        $(el).parent().parent().remove();
        $.ajax({
            url: `/api/branches/${id}`,
            method: 'DELETE',
            success: (data) => {
                if (data.success) {
                    showNotification('success', 'Branch deleted successfully');
                } else {
                    showNotification('error', data.error);
                }
            },
            error: (err) => {
                showNotification('error', "Failed to delete branch");
            }
        });
    }
}

/**
 * @method openEditBranch
 * @description Opens the edit branch modal and fills it with the data of the branch
 * @param {object} el - The element that was clicked
 * @returns {void}
 */
const openEditBranch = (el) => {
    const tr = $(el).parent().parent();
    const id = tr.data('id');
    const name = tr.data('name');
    const location = tr.data('location');
    const office_no = tr.data('office_no');
    const cluster = tr.data('cluster');
    const county = tr.data('county');
    const cluster_name = tr.data('cluster_name');
    const town = tr.data('town');
    const building_name = tr.data('building_name');
    const floor_no = tr.data('floor_no');
    const bm = tr.data('bm');
    const bm_phone = tr.data('bm_phone');
    const bm_email = tr.data('bm_email');

    const form = $('#edit-branch-form');
    form.find('input[name="id"]').val(id);
    form.find('input[name="name"]').val(name);
    form.find('input[name="location"]').val(location);
    form.find('input[name="office_no"]').val(office_no);
    form.find('select[name="cluster_id"]').val(cluster);
    form.find('[name="cluster_name"]').val(cluster_name);
    form.find('input[name="county"]').val(county);
    form.find('input[name="town"]').val(town);
    form.find('input[name="building"]').val(building_name);
    form.find('input[name="floor_no"]').val(floor_no);
    form.find('input[name="bm"]').val(bm);
    form.find('input[name="phone"]').val(bm_phone);
    form.find('input[name="bm_email"]').val(bm_email);

    $('.branch-heading-name').text(`${name}`);
    $('#edit-branch-modal').toggleClass('modal-hidden');
}

/**
 * @method editBranch
 * @description Edits a branch in the database and the UI
 * @param {object} el - The element that was clicked
 * @returns {void}
 */
const editBranch = (el) => {
    const form = $('#edit-branch-form');
    const data = form.serializeArray();
    const initial_el_text = $(el).text();

    const id = form.find('input[name="id"]').val();

    if (validData(data, form)) {
        $(el).text('Updating...').prop('disabled', true).addClass('disabled');
        $.ajax({
            url: `/api/branches/${id}`,
            method: 'PUT',
            data,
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
                showNotification('error', err.message);
            }
        });
    }
}

/**
 * @method generateBranchRow
 * @description Adds a row to the table of branches
 * @param {object} data - cluster object
 * @returns {void}
 */
const generateBranchRow = (data) => {
    $('#branches-info-container .component-info').addClass('hide');
    $('#branches .list').removeClass('hide');
    $('#branches tbody').append(
        `<tr class="bordered"
              data-id="${data.id}"
              data-name="${data.name}"
              data-location="${data.location}"
              data-cluster="${data.cluster.id}"
              data-cluster_name="${data.cluster.name}"
              data-county="${data.county}">
          >
            <td>${data.name}</td>
            <td>${data.location}</td>
            <td>${data.cluster.name}</td>
            <td>${data.county}</td>
            <td>${data.groups}</td>
            <td><i class="fi fi-rs-edit" onclick="openEditBranch(this);"></i></td>
            <td><i class="fi fi-rs-trash" onclick="deleteBranch(this);"></i></td>
          </tr>`
    );
}

/**
 * @method SaveDataCapping
 * @description Saves the data capping for a branch
 * @param {object} el - The element that was clicked
 * @returns {void}
 */
const SaveDataCapping = (el) => {
    const initial_el_text = $(el).text();
    const row = $(el).closest('tr');
    const branchId = row.data('id');
    
    // Get the date input value from the same row
    const fromDate = row.find('input[name="from_date"]').val();
    
    const data = {
        from_date: fromDate  // We only need to send the date
    };

    console.log('Branch ID:', branchId);
    console.log('Data:', data);

    // Simple validation
    if (!fromDate) {
        showNotification('error', 'Please select a date');
        return;
    }

    $(el).text('Updating...').prop('disabled', true).addClass('disabled');
    $.ajax({
        url: `/api/branches/${branchId}/capping`,
        method: 'PUT',
        data,
        success: (response) => {
            $(el).text(initial_el_text).prop('disabled', false).removeClass('disabled');
            if (response.success) {
                showNotification('success', response.message);
                setTimeout(() => {
                    window.location.reload();
                }, 1000);
            } else {
                showNotification('error', response.error);
            }
        },
        error: (err) => {
            $(el).text(initial_el_text).prop('disabled', false).removeClass('disabled');
            showNotification('error', 'An error occurred while updating');
        }
    });
}

/**
 * @method RemoveDataCapping
 * @description Deletes the data capping for a branch
 * @param {object} el - The element that was clicked
 * @returns {void}
 */
const RemoveDataCapping = (el) => {
    const initial_el_text = $(el).text();
    const row = $(el).closest('tr');
    const branchId = row.data('id');

    $(el).text('Removing...').prop('disabled', true).addClass('disabled');
    $.ajax({
        url: `/api/branches/${branchId}/capping`,
        method: 'DELETE',
        success: (response) => {
            $(el).text(initial_el_text).prop('disabled', false).removeClass('disabled');
            if (response.success) {
                showNotification('success', response.message);
                setTimeout(() => {
                    window.location.reload();
                }, 1000);
            } else {
                showNotification('error', response.error);
            }
        },
        error: (err) => {
            $(el).text(initial_el_text).prop('disabled', false).removeClass('disabled');
            showNotification('error', 'An error occurred while removing');
        }
    });
}

