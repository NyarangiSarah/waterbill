/**
 * @method getName
 * @param {string} name
 * @description Returns the first two words of the name
 * @returns {string}
 */
const getName = (name) => {
  const names = name.split(' ');
  if (names.length > 2) {
    return capitalize(`${names.slice(0, 2).join(' ')} ...`);
  }
  return capitalize(names.slice(0, 2).join(' '));
}

/**
 * @method MemberSearch
 * @description Returns the member search component
 * @returns {JSX}
 */
const MemberSearch = () => {
  const [data, setData] = useState([]);
  // const [dataLoaded, setDataLoaded] = useState(false);
  const [dataLoaded, setDataLoaded] = useState(true);
  // const [activeFilter, setActiveFilter] = useState('name');
  // const [searchValue, setSearchValue] = useState('');
  const [cache, setCache] = useState({});
  const [page, setPage] = useState(1);
  
  /**
   * @method fetchData
   * @description fetch data from server
   * @param {string} urlToFetch
   * @returns {Promise}
   */
  const fetchData = async (searchValue, urlToFetch) => {
    if (urlToFetch in cache) {
      return { success: true, data: cache[urlToFetch] };
    }

    const selected_item = $('.custom-select .select-items').find('.same-as-selected');
    let filterValue = (selected_item.data('value') === undefined || selected_item.data('value') === null || selected_item.data('value') === "") ? 'name' : selected_item.data('value');
    
    try {
      let response = await fetch(urlToFetch, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          filter_param: filterValue,
          search_param: searchValue
        })
      });

      let json = await response.json();
      setCache({ ...cache, [urlToFetch]: json });
      return { success: true, data: json };
    } catch (error) {
      showNotification('error', `Error fetching payment schedule data`);
      return { success: false };
    }
  }

  /**
   * @method handleDataFetching
   * @description call fetchData and set data to state
   * @param {string} urlToFetch
   * @returns {Promise}
   */
  const handleDataFetching = async (searchValue, urlToFetch) => {
    setDataLoaded(false);

    let res = await fetchData(searchValue, urlToFetch);
    if (res.success) {
      setData(res.data['payload']);
      setDataLoaded(true);
    }
  }

  // /**
  //  * @method filterCustomSelectOnClick
  //  * @description Handles the filters on click for the custom select
  //  * @returns {void}
  //  */
  // const filterCustomSelectOnClick = () => {
  //   $('.custom-select .select-items').on('click', function () {
  //     const selected_item = $(this).find('.same-as-selected');
  //     const value = selected_item.data('value');
  //     // if (value !== '') {
  //     //   setActiveFilter(value);
  //     // }
  //   });
  // }

  // /**
  //  * @method filterData
  //  * @description Filters the data based on the active filter and search value
  //  * @returns {void}
  //  */
  // const filterData = () => {
  //   if (searchValue === '') {
  //     return data;
  //   }
  //   const results = data.filter((item) => (item[activeFilter]) ? item[activeFilter].toString().toLowerCase().includes(searchValue.toLowerCase()) : false);
  //   return results;
  // }

  /**
   * @method searchInputEvents
   * @description Handles the search input events like opening and changing the value
   * @returns {void}
   */
  const searchInputEvents = () => {
    // event listener for input
    const input = $('input[name="members-search-input"]');
    input.on('focus', () => {
      $('#search-results-container').removeClass('hidden');
    });

    input.on('keyup', () => {
      const val = input.val();
      // setSearchValue(val);
      // search
      (async () => {
        handleDataFetching(val, `/api/members/verified/include_leaving/one_by_one`);
      })();
    });
  }

  /**
   * @method closeSearchResults
   * @description Handles the closing of the search results div container when clicked outside of it
   * @params {event} e
   * @returns {void}
   */
  const closeSearchResults = (e) => {
    const elem = $(e.target);
    const closest = elem.closest('#search-results-container')[0];
    const input = $('input[name="members-search-input"]');
    // check if element is the search results container or child of it
    if (elem[0] === input[0] || elem[0].id === 'search-results-container') {
      return;
    } else if (closest !== undefined) {
      return;
    }
    $('#search-results-container').addClass('hidden');
  }

  useEffect(() => {
    // event listener for the member search input
    searchInputEvents();
    // // event listener for custom select
    // filterCustomSelectOnClick();
    document.addEventListener("click", closeSearchResults);
    // data fetching
    // (async () => {
    //   // handleDataFetching(`/api/members/verified/include_leaving`);
    //   handleDataFetching(`/api/members/verified/include_leaving/one_by_one`);
    // })();
  }, []);

  // const filteredData = filterData();
  // const data_length = filteredData.length;
  const data_length = data.length;
  const itemsPerPage = 5;
  let start = (page - 1) * itemsPerPage;
  let end = start + itemsPerPage;
  const totalPages = Math.ceil(data_length / itemsPerPage);

  return (
    <div className="search-results hidden" id="search-results-container" style={{ padding: '10px' }}>
      {dataLoaded ? (
        <React.Fragment>
          {data_length > 0 ? (
            <div className="list">
              <table>
                <thead>
                  <tr>
                    <td>Member name</td>
                    <td>Phone</td>
                    <td>ID NO</td>
                    <td>Town</td>
                    <td>Village</td>
                  </tr>
                </thead>
                <tbody className="td-height-37 clickable-rows td-width-5">
                  {data.slice(start, end).map((member, index) => (
                    <tr key={index} onClick={() => window.location.href = (member.is_individual_member === null) ? `/members/${member.id}` : `/members/individual/${member.id}`}>
                      <td><p>{(member.name === null) ? 'N/A' : getName(member.name)}</p></td>
                      <td><p>{(member.phone === null) ? 'N/A' : member.phone}</p></td>
                      <td><p>{(member.id_no === null) ? 'N/A' : member.id_no}</p></td>
                      <td><p>{(member.town === null) ? 'N/A' : capitalize(member.town)}</p></td>
                      <td><p>{(member.town === null) ? 'N/A' : getName(member.village)}</p></td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <PaginationButtons page={page} setPage={setPage} totalPages={totalPages} />
            </div>
          ) : (
            <p className="no-result fs-0-8">No results found.</p>
          )}
        </React.Fragment>
      ) : (
        <DataSpinner height={'250px'} />
      )}
    </div>
  )
}

/**
 * ========================================================
 * Rendering of the components to the respective root elements
 * ========================================================
 */
const membersSearchRoot = ReactDOM.createRoot(
  document.getElementById('members-search-results')
);
membersSearchRoot.render(<MemberSearch />);
