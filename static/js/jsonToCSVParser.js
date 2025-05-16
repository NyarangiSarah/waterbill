/**
 * @method parseDataToCSV
 * @description Parses the json data to csv format
 * @param {Array} data - The data to be parsed
 * @param {Array} fields - The fields to be used to parse the data
 * @returns {String}
 */
const parseDataToCSV = (data, fields) => {
  const parseAsync = json2csv.parseAsync;
  // Fields are the headers of the csv file
  const opts = { fields };

  return new Promise((resolve, reject) => {
    parseAsync(data, opts)
      .then(csv => resolve(csv))
      .catch(err => reject(err));
  });
}

/**
 * @method download
 * @description Downloads the csv file
 * @param {String} csv - The csv file to be downloaded
 * @param {String} filename - The filename of the csv file
 * @returns {void}
 */
const download = (data, filename = 'default') => {

  // Creating a Blob for having a csv file format
  // and passing the data with type
  const blob = new Blob([data], { type: 'text/csv' });

  // Creating an object for downloading url
  const url = window.URL.createObjectURL(blob)

  // Creating an anchor(a) tag of HTML
  const a = document.createElement('a')

  // Passing the blob downloading url
  a.setAttribute('href', url)

  // Setting the anchor tag attribute for downloading
  // and passing the download file name
  a.setAttribute('download', `${filename}.csv`);

  // Performing a download with click
  a.click()
}
