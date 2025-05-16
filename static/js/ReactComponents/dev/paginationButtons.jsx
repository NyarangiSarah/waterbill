/**
 * @method PaginationButtons
 * @param {object} props - page (The current page we are in), totalPages (All pages),
 * setPage(Method to change the page state)
 * @description Returns the pagination buttons
 * @returns {JSX}
 */
const PaginationButtons = ({ page, setPage, totalPages }) => {
  const prevPage = () => {
    if (page > 1) {
      setPage(page - 1);
    }
  }

  const nextPage = () => {
    if (page < totalPages) {
      setPage(page + 1);
    }
  }

  return (
    <div className="pagination-buttons flex-row-right vert-hor-center">
      <div className={`pagination-button ${page === 1 ? 'disabled' : ''}`} onClick={prevPage}>
        <p><i className="fi fi-rs-arrow-left"></i></p>
      </div>
      <div className="page-counter fs-0-8">
        Page
        <span className="secondary-color bold"> {page}</span> of
        <span className="bold"> {totalPages}</span>
      </div>
      <div className={`pagination-button ${page === totalPages ? 'disabled' : ''}`} onClick={nextPage}>
        <p><i className="fi fi-rs-arrow-right"></i></p>
      </div>
    </div>
  )
}
