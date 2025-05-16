#!/bin/bash

################################################################################
##                                                                            ##
## This bash script is used to run cron jobs.                                 ##                                       
################################################################################

# Activate the virtual environment in cpanel directory
source /home/bcakenya/virtualenv/public_html/newbca/3.11/bin/activate
cd /home/bcakenya/public_html/newbca || { echo "Unable to change to specified directory"; exit 1; }

# Run the python script to run the cron jobs
python jobs.py
deactivate