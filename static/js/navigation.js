/**
 * @method switchNav
 * @description Switches the navigation bar to the correct page
 * @param {String} hash - The hash of the page to switch to
 * @returns {void}
 */
const switchNav = (hash) => {
    // Links to the sections of the page
    const currentLink = document.querySelector(`${hash}-link`);
    if (!currentLink) {
        console.error(`No element found with selector "${hash}-link"`);
        return;
    }
    const allLinks = Array.from(currentLink.parentNode.children);
    const currentLinkIndex = allLinks.indexOf(currentLink);

    allLinks.forEach((link, index) => {
        link.classList.remove("active");
        link.classList.remove("visited");

        // handle step navigation types
        if (index < currentLinkIndex) {
            if (!link.classList.contains("visited")) {
                link.classList.add("visited");
            }
        } else if (index > currentLinkIndex) {
            if (!link.classList.contains("in-active")) {
                link.classList.add("in-active");
            }
        }
    });

    // ensure that the current link is active
    currentLink.classList.add("active");

    // Display current section of page and hide the others
    const section = document.querySelector(hash);
    const sections = section.parentNode.children;

    for (let i = 0; i < sections.length; i++) {
        sections[i].style.display = "none";
    }
    section.style.display = "block";
}

window.onhashchange = () => switchNav(window.location.hash);

// Clickable table rows
$(document).ready(function ($) {
    $(".clickable-row").click(function () {
        const href = $(this).data("href");
        if (href) {
            window.location = href;
        }
    });

    // All the clickable rows of parent clickable-rows
    $(".clickable-rows").children().click(function () {
        const href = $(this).data("href");
        if (href) {
            window.location = href;
        }
    });

    // handle hash when page reloads
    const hash = window.location.hash;
    if (hash) {
        switchNav(hash);
    }
});

/**
 * @method clickableRow
 * @description makes the row clickable with a redirection depending on the data-href attribute
 * @param {Element} el - The row that is being clicked
 * @returns {void}
 */
const clickableRow = (el) => {
    const href = $(el).data("href");
    if (href) {
        window.location = href;
    }
}

/**
 * @method toggleClass
 * @description toggle the li elements of the navbar, ie the drawer that opens other sub links
 * @param {Element} el - The element that is being clicked to open the links drawer
 * @returns {void}
 */
const toggleNavDrawer = (el) => {
    const li = $(el).parent();
    // const ul = li.parent();
    // const active_el = ul.find('.drop-down-active');

    // if (active_el !== undefined && active_el[0] !== li[0]) {
    //     active_el.toggleClass("drop-down-active");
    // }
    li.toggleClass("drop-down-active");
}

/**
 * @method togglePaymentDrawer
 * @description toggles the showing and hiding of the payment drawer
 * @returns {void}
 */
const togglePaymentDrawer = () => {
    $('#payment-details-drawer').toggleClass("hidden");
}
