"""Third-party UI libraries: pinned cdnjs files with their SRI hashes.

One list for both ways a page gets them: a view that knows it needs one sets
uses_select2 / uses_datatables / uses_calendar / uses_datepicker and
base.html puts the tags in the page ({% vendor %}); for everything else
static/js/ui.js fetches a library the moment the page holds something that
needs it (a dropdown, a table, a calendar, a date field). Each one is themed in
static/css/site.css and gets its words in the page's language."""

from django.utils.translation import gettext as _

CDN = "https://cdnjs.cloudflare.com/ajax/libs/"

LIBRARIES = {
    "jquery": {
        "js": [(CDN + "jquery/3.7.1/jquery.min.js",
                "sha512-v2CJ7UaYy4JwqLDIrZUI/4hqeoQieOmAZNXBeQyjo21dadnwR+8ZaIJVT8EE2iyI61OV8e6M8PP2/4hpQINQ/g==")],
    },
    "select2": {
        "needs": ["jquery"],
        "css": [(CDN + "select2/4.1.0-rc.0/css/select2.min.css",
                 "sha512-aD9ophpFQ61nFZP6hXYu4Q/b/USW7rpLCQLX6Bi0WJHXNO7Js/fUENpBQf/+P4NtpzNX0jSgR5zVvPOJp+W2Kg==")],
        "js": [(CDN + "select2/4.1.0-rc.0/js/select2.min.js",
                "sha512-4MvcHwcbqXKUHB6Lx3Zb5CEAVoE9u84qN+ZSMM6s7z8IeJriExrV3ND5zRze9mxNlABJ6k864P/Vl8m0Sd3DtQ==")],
    },
    "datatables": {
        "needs": ["jquery"],
        "css": [(CDN + "datatables.net-dt/2.1.8/css/dataTables.dataTables.min.css",
                 "sha512-JbyOZyqfBvhWNzVXZy2zUX9Hhp8+JGL15feGcRq1JnS1ZIxEdECKSqT+eLuZ8BvvzGHkxrBdu+EuJLdHk+kQ8g==")],
        "js": [(CDN + "datatables.net/2.1.8/dataTables.min.js",
                "sha512-aB+KD1UH6xhwz0ZLqIGK+if/B83XzgnFzDJtf195axOEqurA7ahWCpl8wgXWVfcMslhnmYigAjYXShrJSlxgWg==")],
    },
    "calendar": {   # FullCalendar 6 (month and list views); it adds its own styles
        "js": [(CDN + "fullcalendar/6.1.22/index.global.min.js",
                "sha512-l/B0GJmJlHwAwwopZ/dvCJChbHC8t0nn+OzwZrrDoM2kO8bmRuaE877El2Lft17/pWELmfO4BVyD4jRq6uMHZg==")],
    },
    "datepicker": {   # flatpickr, with its Bangla months and weekdays
        "css": [(CDN + "flatpickr/4.6.13/flatpickr.min.css",
                 "sha512-MQXduO8IQnJVq1qmySpN87QQkiR1bZHtorbJBD0tzy7/0U9+YIC93QWHeGTEoojMVHWWNkoCp8V6OzVSYrX0oQ==")],
        "js": [(CDN + "flatpickr/4.6.13/flatpickr.min.js",
                "sha512-K/oyQtMXpxI4+K0W7H25UopjM8pzq0yrVdFdG21Fh5dBe91I40pDd9A4lzNlHPHBIP2cwZuoxaUSX0GJSObvGA=="),
               (CDN + "flatpickr/4.6.13/l10n/bn.min.js",
                "sha512-sYDFNzJXo+UA6RtrhkOUMvBlzkVnlGZJOIrj/RavSTQgBmo+nvTyJhc711EZv8gCCbNauijSNlqcF1QQ57Eh2Q==")],
    },
}


def wanted(context):
    """The libraries a view asked for, dependencies first."""
    names = [name for name in ("select2", "datatables", "calendar", "datepicker") if context.get(f"uses_{name}")]
    ordered = []
    for name in names:
        for need in LIBRARIES[name].get("needs", []):
            if need not in ordered:
                ordered.append(need)
        ordered.append(name)
    return [LIBRARIES[name] for name in ordered]


def words():
    """What the widgets say, in the page's language (read by static/js/ui.js)."""
    return {
        "confirm": _("Are you sure?"),
        "select2": {
            "noResults": _("No results found"),
            "searching": _("Searching…"),
            "loadingMore": _("Loading more…"),
            "errorLoading": _("The results could not be loaded."),
            "removeAllItems": _("Remove all items"),
            "removeItem": _("Remove item"),
            "search": _("Search"),
        },
        "dt": {
            "search": "",
            "searchPlaceholder": _("Search"),
            "lengthMenu": _("_MENU_ per page"),
            "info": _("_START_–_END_ of _TOTAL_"),
            "infoEmpty": _("Nothing to show"),
            "infoFiltered": _("(filtered from _MAX_)"),
            "zeroRecords": _("Nothing found"),
            "emptyTable": _("Nothing here yet"),
            "processing": _("Loading…"),
            "paginate": {"first": "«", "previous": "‹", "next": "›", "last": "»"},
            "aria": {"paginate": {"first": _("First page"), "previous": _("Previous page"),
                                  "next": _("Next page"), "last": _("Last page")},
                     # DataTables 2 reads these (not the old sortAscending / sortDescending) and
                     # appends them to the column title as they are, hence the leading ": ".
                     "orderable": _(": Activate to sort"),
                     "orderableReverse": _(": Activate to invert sorting"),
                     "orderableRemove": _(": Activate to remove sorting")},
        },
        "calendar": {
            "today": _("Today"),
            "month": _("Month"),
            "list": _("List"),
            "more": _("more"),
            "allDay": _("All day"),
            "noEvents": _("Nothing booked this month"),
        },
        "date": {"choose": _("Choose a date"), "clear": _("Clear")},
    }
