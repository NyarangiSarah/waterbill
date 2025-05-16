const useState = React.useState;
const useEffect = React.useEffect;

const NewDataLoader = ({ Content, url }) => {
  // data pagination sates
  const [pagePagination, setPagePagination] = useState(1);
  const [currentPageFromFlask, setCurrentPageFromFlask] = useState(0);
  const [totalPagesFromFlask, setTotalPagesFromFlask] = useState(0);
  // data states
  const [data, setData] = useState([]);
  const [additionalData, setAdditionalData] = useState({});
  const [dataLoaded, setDataLoaded] = useState(false);
  const [filters, setFilters] = useState({});
  const [checkIfFiltered, setCheckIfFiltered] = useState('no');
  const [pageTitle, setPageTitle] = useState('');
  const [mappedFilters, setMappedFilters] = useState({});
  const [date_from, setDateFrom] = useState('');
  const [date_to, setDateTo] = useState('');

  // fetch data

  useEffect(() => {
    // fetch data from flask
    const handleDataFetching = async () => {
      setDataLoaded(false);
      // check for available params
      const params = queryParams.entries();
      // merge available param objs
      let date_from_obj = (date_from === '') ? {} : {'date_from': date_from};
      let date_to_obj = (date_to === '') ? {} : {'date_to': date_to};
      let to_fetch_with_filters_obj = { ...filters, ...date_from_obj, ...date_to_obj };
      // const date_filters = ['disbursed_at', 'repayment_date', 'updated_at', 'payment_date', 'due_date'];

      // items perpage & url
      let itemsPerPageToFetchFromFlask = 20;

      // query params angle
      let urlToFetchData = `${url}/${pagePagination}/${itemsPerPageToFetchFromFlask}`
      
      // fetch data - (check for filters)
      let res = null;
      
      if ((params && Object.entries(params).length > 0) || Object.entries(to_fetch_with_filters_obj).length > 0) {
        setCheckIfFiltered('yes');
        // check state objs - (useful on page reload)
        if (Object.entries(to_fetch_with_filters_obj).length === 0) {
          const newQueryParams = loadQueryParamsFilters();
          const { filters } = newQueryParams;
          res = await fetchPostData(urlToFetchData, filters);
        } else {
          res = await fetchPostData(urlToFetchData, to_fetch_with_filters_obj);
        }
      } else {
        res = await fetchGetData(urlToFetchData);
      }

      if (res !== null && res.success) {
        setData(res.data['payload']);
        setAdditionalData(res.data['additional_data']);
        // pagination
        setCurrentPageFromFlask(res.data['current_page']);
        setTotalPagesFromFlask(res.data['all_items_total']);
        // set loaded
        setDataLoaded(true);
      }
    }

    // fetch
    handleDataFetching();
  }, [filters, date_from, date_to, pagePagination]);

  /**
   * @method setFilterKeys
   * @description Sets the filters keys
   * @param {Object} otherFilters
   * @returns {void}
   */
  const setFilterKeys = (otherFilters) => {
    const newOtherFilters = {};
    for (let key in otherFilters) {
      // rename otherFilters key with underscore and lowercase
      newOtherFilters[key.replace(/\s/g, '_').toLowerCase()] = otherFilters[key];
    }
    setFilters({ ...filters, ...newOtherFilters });
  }

  /**
   * @method removeFilter
   * @description Removes a filter from the filters
   * @param {string} filter key to remove from filters
   * @returns {void}
   */
  const removeFilter = (filter) => {
    filter = filter.replace(/\s/g, '_').toLowerCase();
    setFilters((current) => {
      const existing_filters = { ...current };
      delete existing_filters[filter];
      return existing_filters;
    });
  }

  /**
   * @method handleFiltersOnClick
   * @description Handles the filters on click for the custom select
   * @returns {void}
   */
  const handleFiltersOnClick = () => {
    const selectItems = $('.custom-select .select-items');
    // remove click event listener from the custom select
    $(selectItems).off('click');
    $(selectItems).on('click', function (e) {
      const selected_item = $(this).find('.same-as-selected');
      let name = selected_item.text();
      const value = selected_item.data('value');
      name = name.replace(/\s/g, '_').toLowerCase();
      setFilterKeys({ [name]: '' });
      setMappedFilters({ ...mappedFilters, [name]: value });
      switchInputsBasedOnFilter(value);
    });
  }

  /**
   * @method filterInputChange
   * @description handles input filter input change event
   * @param {Element} e - The input being clicked
   * @returns {void}
   */
  const filterInputChange = (e) => {
    const input = $('input');
    // remove event listener from the input
    $(input).off('keyup');
    $(input).on('keyup', function (e) {
      const type = $(this).data('type');
      if (type === 'date-picker') {
        // console.log('date-picker');
        return;
      }
      const val = $(this).val();
      const key = $(this).attr('name').replace(/\s/g, '_').toLowerCase();
      const retrieval = $(this).data('retrieve');
      // update filter with new value
      setFilterKeys({ [key]: val });
      setMappedFilters({ ...mappedFilters, [key]: retrieval });
    });
  }

  /**
   * @method handleSelectChange
   * @description Handles the select change for the select filters except for the custom select
   * @returns {void}
   */
  const handleSelectChange = () => {
    const selects = $('.filter-inputs').find('select');

    // remove event listener from the select
    $(selects).off('change');
    $(selects).on('change', function (e) {
      let name = $(this).attr('name');
      let retrieval = $(this).data('retrieve');
      const value = $(this).val();
      if (!(name in mappedFilters)) {
        const key = name.replace(/\s/g, '_').toLowerCase();
        setFilterKeys({ [key]: value });
        setMappedFilters({ ...mappedFilters, [key]: retrieval });
      } else {
        setFilterKeys({ [name]: value });
      }
    });
  }

  /**
   * @method handleDatePickersChange
   * @description handles input change for the date pickers
   * @returns {void}
   */
  const handleDatePickersChange = () => {
    const datePickers = $('.filter-inputs').find('.date-picker input');

    // remove event listener from the date pickers
    $(datePickers).off('change');
    $(datePickers).on('change', function (e) {
      const activeFilter = $(this).attr('name').replace(/\s/g, '_').toLowerCase();
      const val = $(this).val();
      const retrieval = $(this).data('retrieve');
      const duration = $(this).data('duration');
      if (activeFilter !== '') {
        // update filter with new value
        if (duration === 'date_from') {
          setDateFrom(val);
          setFilterKeys({ [activeFilter]: `${val}-${date_to}` });
        } else {
          setDateTo(val);
          setFilterKeys({ [activeFilter]: `${date_from}-${val}` });
        }
        setMappedFilters({ ...mappedFilters, [activeFilter]: retrieval });
      }
    });
  }

  const loadQueryParamsFilters = () => {
    const mappedFiltersKeys = {};
    const filters = {};
    const params = queryParams.entries();
    const keys = Object.keys(params);

    const title = keys.find(key => key.includes('title'));
    if (title) {
      // Show the title of the page in near the main title
      $('#page-title').text(capitalize(params.title));
      setPageTitle(params.title);
      // remove title from the query params
      keys.splice(keys.indexOf(title), 1);
    }

    keys.forEach((key, index) => {
      if (index % 2 === 0) {
        filters[key] = params[key];
        const retrieval = `${key}_retrieval`;
        mappedFiltersKeys[key] = params[retrieval];
      }
    });

    return { filters, mappedFiltersKeys };
  }

  const setDefaultFilters = () => {
    // const branchValue = $('select[name="branch"]').val();
    const queryParams = loadQueryParamsFilters();
    const { filters, mappedFiltersKeys } = queryParams;
    // filters.branch = branchValue;
    setFilterKeys({ ...filters });
    // mappedFiltersKeys.branch = 'branch.id';
    setMappedFilters({ ...mappedFiltersKeys });
  }

  useEffect(() => {
    (async () => {
      setDefaultFilters();
    })();
  }, []);

  handleFiltersOnClick();
  filterInputChange();
  handleSelectChange();
  handleDatePickersChange();

  return (
    <React.Fragment>
      <DisplayFilters filters={filters} removeFilter={removeFilter} />
      {dataLoaded ? (
        <Content 
          filters={filters} 
          removeFilter={removeFilter} 
          // data={filteredData}
          data={data}
          additionalData={additionalData} 
          pageTitle={pageTitle} 
          setPagePagination={setPagePagination} 
          currentPageFromFlask={currentPageFromFlask} 
          totalPagesFromFlask={totalPagesFromFlask} 
          checkIfFiltered={checkIfFiltered}
        />
      ) : (<DataSpinner height={'350px'} />)}
    </React.Fragment>
  )
}

const allocation_types = {
  '0': 'Membership fee',
  '1': 'Cash collateral',
  '2': 'Insurance fee',
  '3': 'Processing fee',
  '4': 'Loan installment',
  '5': 'Penalty',
  '6': 'Default recovery fee',
  '7': 'Principal',
}

/**
 * 
 * @method DisplayFilters
 * @description Displays the filters to the webpage
 * @param {Object} props { filters - filters applied, removeFilter - state method to remove filter }
 * @returns {JSX}
 */
const DisplayFilters = ({ filters, removeFilter }) => {
  const isFilters = Object.keys(filters).length > 0;
  const [valuesToStrings, setValueStrings] = React.useState({
    'payment_mode': {
      '0': 'Cash',
      '1': 'STK push',
      '2': 'Mpesa C2B',
      '3': 'Bank',
      '4': 'Collateral tr ..',
    },
    'status': {
      '0': 'BM Approval',
      '1': 'CM Approval',
      '2': 'Pending dis..',
      '3': 'Active',
      '4': 'Closed',
      '5': 'Defaulted',
      '-1': 'Rejected',

    },
    'payment_status': {
      'true': 'Resolved',
      'false': 'Pending'
    },
    'allocation_type': allocation_types,
    'installment_status': {
      '0': 'pending',
      '1': 'partial',
      '2': 'paid',
      '3': 'defaulted'
    }
  })

  /**
   * @method transformPayload
   * @description Transforms the payload and map ids to their object data
   * @param {Object} data
   * @returns {Object} transformed data
   */
  const transformPayload = (data) => {
    const payload = {};

    data.forEach((entry) => {
      payload[entry.id] = entry;
    });
    return payload;
  }

  /**
   * @method filterData
   * @description Filters the data based on the filters
   * @returns {Object} of the filtered data
   */
  const filterData = async () => {
    const branches = await fetchData('/api/branches');
    const clusters = await fetchData('/api/clusters');
    return {
      branches: transformPayload(branches.data.payload),
      clusters: transformPayload(clusters.data.payload),
    }
  }

  /**
   * @method getFilterVal
   * @description Gets the filter name from the state
   * @param {String} filter - the filter name
   * @returns {String} the filter name
   */
  const getFilterVal = (filter) => {
    let val = filters[filter];

    if (typeof (val) === 'string') {
      val = val.split('|');
    }

    if (filter in valuesToStrings) {
      let item = valuesToStrings[filter][filters[filter]];

      if (item === undefined && typeof (val) === 'object') {
        item = `${valuesToStrings[filter][val[0]]}|${valuesToStrings[filter][val[1]]}`;
      }
      return item.name || item;
    }
    return filters[filter];
  }

  React.useEffect(() => {
    (async () => {
      const { clusters, branches } = await filterData();
      const new_data = {
        'cluster': clusters,
        'branch': branches,
      }
      setValueStrings({ ...valuesToStrings, ...new_data });
    })();
  }, []);

  return (
    <React.Fragment>
      <hr />

      <div className="applied-filters flex-row-left vert-hor-center">
        <div style={{ marginRight: '10px' }}>
          <p className="fs-0-8">Filters:</p>
        </div>
        <p className="filters-list">
          {isFilters ? Object.keys(filters).map((filter, index) => (
            <span className="applied-filter" key={index}>
              <span className="key-val-pair">
                <span className="key">{(capitalize(filter.replace(/_/g, ' ')) === 'Group Member' || capitalize(filter.replace(/_/g, ' ')) === 'Group Member.is Individual Member') ? 'Individual Member' : capitalize(filter.replace(/_/g, ' '))}</span>:
                <span className="value dull-black normal-weight"> {getFilterVal(filter)}</span>
              </span>
              <span className="icon" onClick={() => removeFilter(filter)}><i className="fi fi-rs-cross-small"></i></span>
            </span>
          )) : (<span className="fs-0-8 dull-black">No applied filters</span>)}
        </p>
      </div>

      <hr />
    </React.Fragment>
  )
}

/**
 * @method queryParams
 * @description Returns the query params for the current page
 * @returns {object}
 */
const queryParams = {
  searchParams: new URLSearchParams(window.location.search),
  get: function (key) {
    return this.searchParams.get(key)
  },
  entries: function () {
    return Object.fromEntries(this.searchParams.entries())
  }
}

/**
 * @method ContentLoader
 * @description Loads the content to the webpage
 * @returns {JSX}
 */

const ContentLoader = ({ RowHeader, RowFooter, Row, data, pageName, additionalData, checkIfFiltered, setPagePagination, totalPagesFromFlask, currentPageFromFlask }) => {
  // pagination variables
  const itemsPerPage = 20;
  const totalPages = Math.ceil(totalPagesFromFlask / itemsPerPage);

  return (
    <React.Fragment>
      <div className="rows">
        {totalPagesFromFlask > 0 ? (
          <React.Fragment>
            <RowHeader />
            {data.map((item, index) => (
              <Row data={item} key={index} additionalData={additionalData} />
            ))}
            <RowFooter data={data} additionalData={additionalData} checkIfFiltered={checkIfFiltered} />
            <PaginationButtons page={currentPageFromFlask} setPage={setPagePagination} totalPages={totalPages} />
          </React.Fragment>
        ) : (
          <NoDataFound pageName={pageName} />
        )}
      </div>
    </React.Fragment>
  )
}

/**
 * @method NoDataFound
 * @description Displays the no data found message to the webpage when no data is found
 * @returns {JSX}
 */
const NoDataFound = ({ pageName }) => {
  return (
    <div className="flex-col-center vert-hor-center" style={{ height: '60vh' }}>
      <div>
        <img src="/static/images/stickers/no-data.png" alt="no-data-found" />
      </div>
      <div>
        <p className="dull-black">No <span className="bold black">{pageName.toLowerCase()}</span> data found.</p>
      </div>
    </div>
  );
}