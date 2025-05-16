// Calendar config for created at datepicker
const created_at_date_config = {
    dateFormat: 'd/m/Y',
    maxDate: 'today',
}

$('#created-at-date-picker input').flatpickr?.(created_at_date_config);

// Opening and closing meeting scheduling overlay
const schedulingContainer = document.querySelector('#meeting-scheduling-container');
const new_group_form = $('#new-group-form');

/**
 * @method toggleScheduleContainer
 * @description Toggles the meeting scheduling overlay, closing and opening it
 * @returns {void}
 */
const toggleScheduleContainer = () => {
    schedulingContainer.classList.toggle('close-div');
}


const toggleElementCloseDiv = (element_id) => {
    const container = $(`#${element_id}`);
    $(container).toggleClass('close-div');
}
/**
 * @method validateStep1
 * @description Validates the first step of the group creation process
 * @returns {void}
 */
const validateStep1 = () => {
    const data = new_group_form.serializeArray();
    const step1_validation = ["name", "county", "sub_county", "town", "village",
        "branch_id", "bdo_id"];
    const filter_step1_data = data.filter(item => step1_validation.includes(item.name));

    if (validData(filter_step1_data, new_group_form)) {
        toggleSavingIndicatorOverlay();
        $.ajax({
            url: '/groups/create',
            type: 'POST',
            data,
            success: (response) => {
                if (response.success) {
                    new_group_form.find('input[name="group_id"]').val(response['payload']['id']);
                    toggleSavingIndicatorOverlay();
                    showNotification('success', response['message'], 3);
                    window.location.hash = '#step-2';
                }
            },
            error: (error) => {
                toggleSavingIndicatorOverlay();
                showNotification('error', error['responseJSON']['error']);
            }
        });
    }
}

const validateStep2 = () => {
    const data = new_group_form.serializeArray();
    const step2_validation = ["day", "time", "meeting_location", "description"];
    const group_id = new_group_form.find('input[name="group_id"]').val();
    const filter_step2_data = data.filter(item => step2_validation.includes(item.name));

    if (group_id === '') {
        window.location.hash = '#step-1';
        return;
    }

    if (validData(filter_step2_data, new_group_form)) {
        toggleSavingIndicatorOverlay();
        $.ajax({
            url: `/groups/${group_id}/create/schedule_meeting`,
            type: 'POST',
            data: data,
            success: (response) => {
                if (response.success) {
                    toggleSavingIndicatorOverlay();
                    showNotification('success', response['message'], 3);
                    window.location.hash = '#step-3';
                }
            },
            error: (error) => {
                toggleSavingIndicatorOverlay();
                showNotification('error', error['responseJSON']['error']);
            }
        });
    }
}

const getNewMembersData = () => {
    const container = $('#new-members-container');
    const children = container.children();
    const data = [];
    children.each((index, child) => {
        const name = $(child).find('input[name="member_name"]').val().trim();
        const sir_name = $(child).find('input[name="sir_name"]').val().trim();
        const id_no = $(child).find('input[name="member_id_no"]').val().trim();
        const business_type = $(child).find('input[name="business_type"]').val().trim();
        const phone = $(child).find('input.contact').val().trim();
        const alt_phone = $(child).find('input.alt_contact').val().trim();

        data.push({
            name: `${sir_name} ${name}`,
            id_no,
            business_type,
            phone,
            alt_phone_no: alt_phone || null
        });
    });
    return data;
}

const validateMembersData = () => {
    const container = $('#new-members-container');
    const children = container.children();
    let isValid = true;
    children.each((index, child) => {
        const name = $(child).find('input[name="member_name"]');
        const sir_name = $(child).find('input[name="sir_name"]');
        const id_no = $(child).find('input[name="member_id_no"]');
        const business_type = $(child).find('input[name="business_type"]');
        const phone = $(child).find('input.contact');
        const alt_phone = $(child).find('input.alt_contact');

        const els = [name, sir_name, id_no, business_type, phone, alt_phone];

        els.forEach((el) => {
            const val = $(el).val().trim();
            $(el).removeClass('input-error');
            $(el).next().addClass('hide');
            console.log($(el).attr('name'))
            if (val.length === 0 && $(el).attr('name') !== 'alt_contact') {
                $(el).addClass('input-error');
                $(el).next().removeClass('hide').text('This field is required');
                isValid = false;
            } else if (($(el).attr('name') === 'phone' || ($(el).attr('name') === 'alt_contact' && val.length > 0)) && val.length < 10) {
                $(el).addClass('input-error');
                $(el).next().removeClass('hide').text('Phone number must be 10 digits');
                isValid = false;
            }
        });
    });
    return isValid;
}

const validateForGroupCreation = (el) => {
    const data = new_group_form.serializeArray();
    const initial_text = $(el).html();
    // const alt_phones = new_group_form.find('input[name="alt_contact"]');
    const group_id = new_group_form.find('input[name="group_id"]').val();
    let isValid = true;

    isValid = validateMembersData();
    if (group_id === '') {
        window.location.hash = '#step-1';
        return;
    }

    if (isValid) {
        const members = getNewMembersData();
        data.push({
            name: 'members',
            value: JSON.stringify(members)
        });
        //  send ajax request
        toggleSavingIndicatorOverlay();
        $(el).text('Creating group...').prop('disabled', true).addClass('disabled');
        $.ajax({
            url: `/groups/${group_id}/create/new_members`,
            type: 'POST',
            data: data,
            success: (response) => {
                toggleSavingIndicatorOverlay();
                $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
                if (response.success) {
                    showNotification('success', 'Group created successfully');
                    setTimeout(() => {
                        window.location = `/groups/${response['payload']['id']}`;
                    }, 1000);
                } else {
                    showNotification('error', response.message, 30);
                }
            },
            error: (error) => {
                toggleSavingIndicatorOverlay();
                $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
                showNotification('error', error['responseJSON']['error']);
            }
        });
    }
}

const addNewMemberEntry = () => {
    const container = $('#new-members-container');
    const row = `<div class="input-fields flex-row-space-between w-6 marg-b-10">
          <div class="flex-col-left field">
            <label for="sir_name">Surname</label>
            <input type="text" id="sir_name" name="sir_name" />
            <p class="error-txt hide"></p>
          </div>
          <div class="flex-col-left field">
            <label for="member_name">Member name</label>
            <input type="text" id="member_name" name="member_name" />
            <p class="error-txt hide"></p>
          </div>
          <div class="flex-col-left field">
            <label>ID Number</label>
            <input type="number" name="member_id_no" />
            <p class="error-txt hide"></p>
          </div>
          <div class="flex-col-left field">
            <label for="business_type">Business type</label>
            <input type="text" id="business_type" name="business_type" />
            <p class="error-txt hide"></p>
          </div>
          <div class="flex-col-left field">
            <label>Contact</label>
            <input type="number" name="phone" class="contact" />
            <p class="error-txt hide"></p>
          </div>
          <div class="flex-col-left field">
            <label>Alt contact</label>
            <input type="number" name="alt_contact" class="alt_contact" />
            <p class="error-txt hide"></p>
          </div>
          <div class="delete-entry-container">
            <div class="flex-col-left field delete-entry" onclick="removeRowEntryStep2(this);">
              <i class="fi fi-rs-cross-circle"></i>
            </div>
          </div>
        </div>`;
    container.append(row);
}

const scheduleMeeting = (el, url = '') => {
    const form = $('#meeting-scheduling-form');
    const data = form.serializeArray();
    const initial_text = $(el).html();
    const id = form.find('input[name="group_id"]').val().trim();

    if (validData(data, form)) {
        if (!url) {
            url = `/groups/${id}/schedule_meeting`;
        }
        $(el).text('Scheduling...').prop('disabled', true).addClass('disabled');
        $.ajax({
            url,
            type: 'POST',
            data: data,
            success: (response) => {
                $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
                if (response.success) {
                    showNotification('success', response.message);
                    setTimeout(() => {
                        window.location.reload();
                    }, 1000);
                } else {
                    showNotification('error', response.error);
                }
            },
            error: (error) => {
                $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
                showNotification('error', error.responseJSON.error);
            }
        });
    }
}

const saveNewMeetingParameters = (el, group_id) => {
    const form = $('#meeting-parameters-form');
    const data = form.serializeArray();
    const initial_text = $(el).html();
    // const id = form.find('input[name="group_id"]').val().trim();

    if (validData(data, form)) {
        const url = `/groups/${group_id}/meeting_params`;
        $(el).text('Saving ...').prop('disabled', true).addClass('disabled');

        $.ajax({
            url,
            type: 'PUT',
            data: data,
            success: (response) => {
                $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
                if (response.success) {
                    showNotification('success', response.message);
                    setTimeout(() => {
                        window.location.reload();
                    }, 1000);
                } else {
                    showNotification('error', response.error);
                }
            },
            error: (error) => {
                $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
                showNotification('error', error.responseJSON.error);
            }
        });
    } else {
        showNotification('error', 'Please fill all the required fields');
    }
}

const openScheduleContainerForEditing = () => {
    const form = $('#meeting-scheduling-form');
    const meeting_div = $('#scheduled-meeting-container');

    // get id data attribute
    // const id = meeting_div.data('id');
    const location = meeting_div.data('location');
    const date = meeting_div.data('date');
    const time = meeting_div.data('time');
    const description = meeting_div.data('description');

    form.find('input[name="location"]').val(capitalize(location));
    form.find('input[name="date"]').val(date);
    form.find('input[name="time"]').val(time);
    form.find('textarea[name="description"]').val(capitalize(description));
    schedulingContainer.classList.toggle('close-div');
}

const rescheduleMeeting = (el) => {
    const form = $('#meeting-scheduling-form');
    const id = form.find('input[name="group_id"]').val().trim();
    const meeting_id = form.find('input[name="meeting_ref"]').val().trim();
    scheduleMeeting(el, `/groups/${id}/reschedule_meeting/${meeting_id}`);
}

const deleteSchedule = (el) => {
    const meeting_div = $('#scheduled-meeting-container');
    const id = meeting_div.data('id');
    const initial_text = $(el).html();

    const data = {
        id
    }

    $(el).text('Deleting...').prop('disabled', true).addClass('disabled');

    $.ajax({
        url: '/groups/delete_schedule',
        type: 'DELETE',
        data,
        success: (response) => {
            $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
            if (response.success) {
                showNotification('success', response.message);
                setTimeout(() => {
                    window.location.reload();
                }, 1000);
            } else {
                showNotification('error', response.error);
            }
        },
        error: (error) => {
            $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
            showNotification('error', error.responseJSON.error);
        }
    });
}

/**
 * @method constructFields
 * @description Constructs in the results area
 * @param {Element} e - The element that triggered the event, in this case the one being clicked
 * @param {string} url - The url to fetch the data from
 * @param {Function} rowConstructHandler - The callback function to be called after
 * the constructed row is added to the DOM
 */
const constructFields = async (e, url, rowConstructHandler, resultsHandler = null) => {
    const search_results_div = $(e).parent();
    const not_found_p = $(search_results_div).find('.no-result');
    const list_div = $(search_results_div).find('div.list');
    const tbody = $(list_div).find('table tbody');
    const data = await getData(url);


    if (data.length === 0) {
        handleNotFound(not_found_p, list_div);
    } else {
        const val = $(e).val();
        // if val in numeric search ids else search name
        if (val.match(/^\d+$/)) {
            const filtered_data = data.filter(d => d['id'].toString().includes(val));
            if (resultsHandler) {
                resultsHandler(filtered_data, not_found_p, list_div, tbody, filtered_data, rowConstructHandler, data);
            } else {
                constructResultsRows(not_found_p, list_div, tbody, filtered_data, rowConstructHandler, data);
            }
        } else {
            const filtered_data = data.filter(d => d.name.toLowerCase().includes(val.toLowerCase()));
            if (resultsHandler) {
                resultsHandler(not_found_p, list_div, tbody, filtered_data, rowConstructHandler, data);

            } else {
                constructResultsRows(not_found_p, list_div, tbody, filtered_data, rowConstructHandler, data);
            }
        }
    }
}

/**
 * @method constructMemberSearchFields
 * @description Constructs in the results area
 * @param {Element} e - The element that triggered the event, in this case the one being clicked
 * @param {string} url - The url to fetch the data from
 * @param {Function} rowConstructHandler - The callback function to be called after
 * the constructed row is added to the DOM
 */
const constructMemberSearchFields = async (e, url, rowConstructHandler, resultsHandler = null) => {
    const search_results_div = $(e).parent();
    const not_found_p = $(search_results_div).find('.no-result');
    const list_div = $(search_results_div).find('div.list');
    const tbody = $(list_div).find('table tbody');
    const data = await getData(url);


    if (data.length === 0) {
        handleNotFound(not_found_p, list_div);
    } else {
        const val = $(e).val();
        // if val in numeric search ids else search name
        if (val.match(/^\d+$/)) {
            const filtered_data = data.filter(d => d['id_no'].toString().includes(val));
            constructSearchMembersRows(not_found_p, list_div, tbody, filtered_data, rowConstructHandler, data);
        } else {
            const filtered_data = data.filter(d => d.name.toLowerCase().includes(val.toLowerCase()));
            constructSearchMembersRows(not_found_p, list_div, tbody, filtered_data, rowConstructHandler, data);
        }
    }
}

/**
 * @method constructSearchMembersRows
 * @description Handles the construction of the rows in the results table
 * @param {Element} not_found_p - The paragraph element to be shown
 * @param {Element} list_div - The div element to be hidden holds the table
 * @param {Element} tbody - The tbody element to be appended to
 * @param {Array} data - The data to be appended to the table
 * @param {Function} rowConstructHandler - The method to be called when the constructed row is clicked
 * @param {Array} all_data - All the data of members
 * @returns {void}
 */
const constructSearchMembersRows = (not_found_p, list_div, tbody,
    data, rowConstructHandler, all_data) => {
    if (data.length === 0) {
        handleNotFound(not_found_p, list_div);
        return;
    }
    handleFound(not_found_p, list_div);
    $(tbody).empty();
    data.forEach((member) => {
        const row = `
           <tr data-id="${member.id_no}">
               <td>
                   <p>${capitalize(member.name)}</p>
               </td>
               <td>${member.id_no}</td>
               <td>${member.phone}</td>
           </tr>`;
        $(tbody).append(row);
        //    attach event to row
        $(tbody).find('tr:last-child').click(() => rowConstructHandler(member, all_data));
    });
}

/**
 * @method handleFound
 * @description Handles the case when results are found. Disables not found paragraph
 * of the results div and shows table
 * @param {Element} not_found_p - The paragraph element to be shown
 * @param {Element} list_div - The div element to be hidden holds the table
 * @returns {void}
 */
const handleFound = (not_found_p, list_div) => {
    $(not_found_p).addClass('hide');
    $(list_div).removeClass('hide');
}

/**
 * @method handleNotFound
 * @description Handles the case when no results are found. Enables not found paragraph
 * in the results div and hides table
 * @param {Element} not_found_p - The paragraph element to be shown
 * @param {Element} list_div - The div element to be hidden holds the table
 * @returns {void}
 */
const handleNotFound = (not_found_p, list_div) => {
    $(not_found_p).removeClass('hide');
    $(list_div).addClass('hide');
}

/**
 * @method constructResultsRows
 * @description Handles the construction of the rows in the results table
 * @param {Element} not_found_p - The paragraph element to be shown
 * @param {Element} list_div - The div element to be hidden holds the table
 * @param {Element} tbody - The tbody element to be appended to
 * @param {Array} data - The data to be appended to the table
 * @param {Function} rowConstructHandler - The method to be called when the constructed row is clicked
 * @param {Array} all_data - All the data of members
 * @returns {void}
 */
const constructResultsRows = (not_found_p, list_div, tbody,
    data, rowConstructHandler, all_data) => {
    if (data.length === 0) {
        handleNotFound(not_found_p, list_div);
        return;
    }
    handleFound(not_found_p, list_div);
    $(tbody).empty();
    data.slice(0, 10).forEach((group) => {
        const row = `
           <tr data-href="/groups/${group.id}" onclick="clickableRow(this);">
               <td><p>${capitalize(group.name)}</p></td>
               <td>${group.id}</td>
               <td>${group.members.length}</td>
               <td>${capitalize(group.chairperson?.name || '-')}</td>
               <td>${group.chairperson?.phone || '-'}</td>
           </tr>`;
        $(tbody).append(row);
        //    attach event to row
        $(tbody).find('tr:last-child').click(() => rowConstructHandler(member, all_data));
    });
}


const addNewMember = (el) => {
    const form = $('#add-new-members');
    const data = form.serializeArray();
    const group_id = form.find('input[name="group_id"]').val().trim();
    const initial_text = $(el).html();

    if (validData(data, form, ['alt_phone'])) {
        const formData = new FormData();
        data.forEach(d => formData.append(d.name, d.value));
        $(el).text('Adding member...').prop('disabled', true).addClass('disabled');
        $.ajax({
            url: `/groups/${group_id}/members/add`,
            type: 'POST',
            data,
            success: (response) => {
                $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
                if (response.success) {
                    showNotification('success', response.message);
                    setTimeout(() => {
                        window.location.href = `/members/new/${response['payload']['id']}`;
                    }, 1000);
                } else {
                    showNotification('error', response.error);
                }
            },
            error: (error) => {
                $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
                showNotification('error', error.responseJSON.error);
            }
        });
    }
}

/**
 * @method updateGroupDetails
 * @description Updates the group details
 * @param {Element} el - The button element to be clicked, the one submitting the form
 * @returns {void}
 */
const updateGroupDetails = (el, group_id) => {
    const form = $('#update-group-details-form');
    const data = form.serializeArray();

    if (validData(data, form)) {
        const initial_text = $(el).html();
        $(el).text('Updating...').prop('disabled', true).addClass('disabled');
        $.ajax({
            url: `/groups/${group_id}`,
            type: 'PATCH',
            data,
            success: (response) => {
                $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
                if (response.success) {
                    showNotification('success', response['message'], 3);
                    setTimeout(() => {
                        window.location.reload();
                    }, 1000);
                }
            },
            error: (error) => {
                $(el).html(initial_text).prop('disabled', false).removeClass('disabled');
                showNotification('error', error['responseJSON']['error']);
            }
        });
    }
}

/**
   * @method closeUpdateGroupDetails
   * @description Handles the closing of the update group container when clicked outside of it
   * @params {event} e
   * @returns {void}
   */
const closeUpdateGroupDetails = (e) => {
    const elem = $(e.target);
    const closest = elem.closest('#update-group-overlay')[0];
    const button_closest = elem.closest('.group-config-button')[0];
    const calendar = elem.closest('.flatpickr-calendar')[0];

    if (button_closest !== undefined || calendar !== undefined || elem[0].id === 'update-group-overlay') {
        return;
    } else if (closest !== undefined) {
        return;
    }
    $('#update-group-overlay').addClass('hidden');
}

/**
 * @method toggleOpenUpdateGroupDetails
 * @description Handles the opening of the update group container
 * @returns {void}
 */
const toggleOpenUpdateGroupDetails = () => {
    $('#update-group-overlay').toggleClass('hidden');
}

document.addEventListener("click", closeUpdateGroupDetails);
