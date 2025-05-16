const useState = React.useState;
const useEffect = React.useEffect;

const DataLoader = ({ Content, url, sectionPageName = null }) => {
  const defaultUrl = url;

  const [data, setData] = useState([]);
  const [additionalData, setAdditionalData] = useState({});
  const [dataLoaded, setDataLoaded] = useState(false);
  const [filters, setFilters] = useState({});
  const [pageTitle, setPageTitle] = useState('');
  const [mappedFilters, setMappedFilters] = useState({});
  const [date_from, setDateFrom] = useState('');
  const [date_to, setDateTo] = useState('');

  const handleDataFetching = async (urlToFetch = defaultUrl) => {
    setDataLoaded(false);
    let res = await fetchData(urlToFetch);
    if (res.success) {
      setData(res.data['payload']);
      setAdditionalData(res.data['additional_data']);
      setDataLoaded(true);
    }
  }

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

  const date_filters = ['disbursed_at', 'repayment_date', 'updated_at', 'payment_date', 'due_date'];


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

  const checkWhetherNeedsAdditionalData = (entry) => {
    const keysForAdditionalData = ['loan'];
    let newEntry = entry;
    keysForAdditionalData.forEach((key) => {
      if (key in entry) {
        newEntry = additionalData[entry[key]];
      }
    });
    return newEntry;
  }

  /**
   * @method traverseEntryWithStringKey
   * @description Returns the traversed entry depending on the key provided
   * @param {Object} entry
   * @param {string} key
   * @returns {string} traversed value, must be string or integer
   */
  const traverseEntryWithStringKey = (entry, key) => {
    const split_mapped_key = mappedFilters[key].split('.');
    let value = null;

    if (!(split_mapped_key[0] in entry)) {
      entry = checkWhetherNeedsAdditionalData(entry);
    }

    split_mapped_key.forEach((k) => {
      if (value === null) {
        value = entry[k];
      } else {
        value = value[k];
      }
    });
    
    return value;
  }

  /**
   * @method filterData
   * @description Filters the data based on the filters
   * @returns {Array} of the filtered data
   */
  const filterData = () => {
    let filteredData = data;

    for (const [key, val] of Object.entries(filters)) {
      if (key !== undefined && val !== '') {
        if (date_filters.includes(mappedFilters[key])) {
          const dates = val.split('-');
          // date today with slashes
          const date_today = new Date().toISOString().split('T')[0];
          // filteredData = filteredData.filter(loan => dateBetweenRange(traverseEntryWithStringKey(loan, key).toString().toLowerCase(), dates[0] || date_today, dates[1] || ''));
          filteredData = filteredData.filter(loan => dateBetweenRange(((traverseEntryWithStringKey(loan, key) === null) ? '' : traverseEntryWithStringKey(loan, key).toString().toLowerCase()), dates[0] || date_today, dates[1] || ''));
        } else {
          const newVals = val.split('|');
          // handling or in values ie, pending|disbursed etc
          const newData = [];
          newVals.forEach((newVal) => {
            newVal = (newVal === 'null') ? null : newVal;
            const results = filteredData.filter((loan) => ((typeof traverseEntryWithStringKey(loan, key) === 'string' || typeof traverseEntryWithStringKey(loan, key) === 'number' || typeof traverseEntryWithStringKey(loan, key) === 'boolean') && newVal !== null) ? traverseEntryWithStringKey(loan, key).toString().toLowerCase().includes(newVal.toLowerCase()) : traverseEntryWithStringKey(loan, key) === newVal);
            newData.push(...results);
          });
          filteredData = newData;
        }
      }
    }
    return filteredData;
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
      // loadQueryParamsFilters();
      setDefaultFilters();
      handleDataFetching();
    })();
  }, []);

  handleFiltersOnClick();
  filterInputChange();
  handleSelectChange();
  handleDatePickersChange();

  let filteredData = filterData();

  // Provision to arrange installments
  if (sectionPageName !== null) {
    // SORTED - (by loan id desceding, due date ascending) - WITH TOTALS
    // Function to sort the array by loan ID (descending) and due date (ascending)
    const sortByLoanAndDate = (arr) => {
      return arr.sort((a, b) => {
        // If loan IDs are different, sort by loan ID in descending order (larger loan ID first)
        if (a.loan !== b.loan) {
          return b.loan - a.loan;
        }
        // If loan IDs are the same, sort by due date in ascending order (earlier due date first)
        return new Date(a.due_date) - new Date(b.due_date);
      });
    }

    // Function to add totals objects for each loan group
    const addTotals = (sortedArray) => {
      // Reduce function to group objects by their "loan" ID property
      const loanGroups = sortedArray.reduce((groups, item) => {
        const key = item.loan; // Use "loan" property as the grouping key
        // Initialize an object for the current loan group if it doesn't exist
        groups[key] = groups[key] || { ...item, amount: 0, amount_paid: 0 };
        // Accumulate total amount and amount_paid for the current loan group
        groups[key].amount += item.amount;
        groups[key].amount_paid += item.amount_paid;
        // return
        return groups;
      }, {});
    
      // Create a new array to hold the sorted data with totals objects
      const withTotals = [];
      let lastLoan = null; // Keep track of the previously encountered loan ID
    
      // Iterate through the sorted array in reverse order (from the end)
      for (let i = sortedArray.length - 1; i >= 0; i--) {
        const currentItem = sortedArray[i];
        // Check if we encountered a new loan group (different loan ID)
        if (currentItem.loan !== lastLoan) {
          // Create a totals object for the new loan group from the corresponding group data
          const totalItem = { ...loanGroups[currentItem.loan] };
          // Set the status property of the totals object to match the current item's status
          totalItem.status = currentItem.status;
          // Set cycle_number and due_date to null for the totals object
          totalItem.cycle_number = null;
          totalItem.due_date = null;
          // Add the totals object to the end of the "withTotals" array
          withTotals.push(totalItem);
          // Update the lastLoan variable to track the current loan group
          lastLoan = currentItem.loan;
        }
        // Add the original item (not a totals object) to the "withTotals" array
        withTotals.push(currentItem);
      }
      // Reverse the "withTotals" array to get the desired order with totals objects at the end
      return withTotals.reverse();
    }
    
    // Sort a copy of the original array to avoid mutation
    filteredData = addTotals(sortByLoanAndDate(filteredData.slice()));
  }

  return (
    <React.Fragment>
      <DisplayFilters filters={filters} removeFilter={removeFilter} />
      {dataLoaded ? (
        <Content filters={filters} removeFilter={removeFilter} data={filteredData}
          additionalData={additionalData} pageTitle={pageTitle} />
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
const ContentLoader = ({ RowHeader, RowFooter, Row, data, pageName, additionalData }) => {
  // pagination variables
  const [page, setPage] = useState(1);
  const data_length = data.length;
  const itemsPerPage = 20;
  let start = (page - 1) * itemsPerPage;
  let end = start + itemsPerPage;
  const totalPages = Math.ceil(data_length / itemsPerPage);

  return (
    <React.Fragment>
      <div className="rows">
        {data_length > 0 ? (
          <React.Fragment>
            <RowHeader />
            {data.slice(start, end).map((item, index) => (
              <Row data={item} key={index} additionalData={additionalData} />
            ))}
            <RowFooter data={data} additionalData={additionalData} />
            <PaginationButtons page={page} setPage={setPage} totalPages={totalPages} />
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
