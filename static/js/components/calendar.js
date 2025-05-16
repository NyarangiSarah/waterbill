const meeting_status = {
  0: 'not_started',
  1: 'pending_start',
  2: 'in_progress',
  3: 'meeting_ended',
}

document.addEventListener('DOMContentLoaded', function () {
  const calendarEl = document.getElementById('calendar');
  const group_id = $('input[name="group_id"]').val();
  const calendar = new FullCalendar.Calendar(calendarEl, {
    editable: true,
    initialView: 'dayGridMonth',
    themeSystem: 'bootstrap5',

    eventDidMount: function (info) {
      const el = info.el;
      $(el).tooltip({
        title: info.event.extendedProps.description,
        placement: "top",
        trigger: "hover",
        container: "body"
      });
      const status = info.event.extendedProps.status;
      $(el).addClass(`${meeting_status[status]}`);
    },
    eventSources: {
      url: `/api/calendar/meetings/${group_id}`,
      display: 'block',
    },
  });
  calendar.render();
});
