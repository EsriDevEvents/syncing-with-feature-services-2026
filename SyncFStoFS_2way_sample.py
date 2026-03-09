# Create replicas and Syncs Replicas with 2 way sync
# This script creates replicas for source and target feature services
# This script also has functions to synchronize the services
# Prerequisites:
# - ** Requires ArcGIS Enterprise 12.1 or newer
# - this script does not publish, you'll need to provide the source and target service URLs
# - it assumes the services are on the same server
# - it provides variables that should be set to skip or run creating replicas or syncing replicas
# - It expects a file called: pd.txt that has the password to your enterprise
# - It expects a file called: replicaId.txt where it writes the replica when it is generated in the script

import json
import requests
import urllib.request
import sys

### ---------------  Helper functions ---------------

# Disable requests warnings
try:
    # For requests library >= 2.16
    import urllib3
    urllib3.disable_warnings(
        urllib3.exceptions.InsecureRequestWarning)
except:
    pass

def readFile(filename):
    file = open(filename, 'r')
    value = file.read()
    file.close()
    return value

def writeFile(filename, value):
    file = open(filename, 'w')
    file.write(value)
    file.close()

def getToken(baseURL, portalAdmin, portalAdminPwd):
    """Generates a token"""
    tokenURL = "{}/portal/sharing/rest/generateToken".format(baseURL)
    params = dict(username=portalAdmin,
              password=portalAdminPwd,
              client='referer',
              referer='https://www.esri.com')
    request = openURL(tokenURL, params)
    token = request['token']
    return token

def openURL(url, params=None, method="POST", files=None, proxy=None):
    """Opens a url with optional parameters, method defaults to POST, and optional files"""
    #If parameters are not provided, assume JSON
    if not params:
        params = {"f":"json"}

    #If parameters are provided and format not added, included JSON
    elif not "f" in params:
        params.update({"f":"json"})
    if proxy:
        proxy = {"https":proxy}

    #Define the referer header for requests with a token
    headers = {"referer":"https://www.esri.com"}

    #If it's a GET request, use requests.get
    if method.upper() == "GET":
        resp = requests.get(url,params=params,verify=False,proxies=proxy,headers=headers)

    #If it's a POST request, use requests.post
    elif method.upper() == "POST":
        resp = requests.post(url,data=params,files=files,verify=False,proxies=proxy,headers=headers)

    #Else, throw an exception
    else:
        raise Exception("The method argument must be either GET or POST.")

    #Convert response to JSON and return it
    return json.loads(resp.content.decode("utf-8"))

def uploadFile(serviceName, file):
    """This function calls upload in the REST API
    It returns the item ID"""
    uploadFilePOST = {'file': ('delta.geodatabase', urllib.request.urlopen(file))}
    uploadFileURL = f"{serviceName}/uploads/upload"
    response = openURL(uploadFileURL, {'description' : 'delta file', "f" : 'json', "token": portaltoken}, "POST", uploadFilePOST)
    return response

# --------------- START  ---------------

# Connect to Enterprise
referenceFSEnt = "https://myserver.esri.com/server/rest/services/pole_inspections/FeatureServer"
hostedFSEnt = "https://myserver.esri.com/server/rest/services/Hosted/pole_inspections_h/FeatureServer"
portaltoken = getToken("https://myserver.esri.com/", "admin", readFile("pd.txt"))

# Set the replicaID
replicaID = readFile("replicaID.txt")

# --------------- CREATE REPLICA ---------------

# Create the replica if not already created
if replicaID == "":

    # Epoch timestamp from which to create the replicas
    serverGen = 1773026921000

    # Create a replica on the source/reference feature service in Enterprise
    createRelicaURL = f"{referenceFSEnt}/createReplica"
    createReplicaPOST = {"layers": 0,
                         "geometry": json.dumps({"ymin": 1862504.6910291165,"xmin": 1026685.3066850938,"ymax": 1872012.4922234491,"xmax": 1036478.2631490119}),
                         "syncModel": "perLayer",
                         "replicaOptions": json.dumps({"registerReplicaForServer":{ "refLayerServerGens": [{"id": 0,"serverGen": serverGen,"serverSibGen": serverGen}]}}),
                         "targetType": "server",
                         "syncDirection": "bidirectional",
                         "async": False,
                         "token": portaltoken}
    createReplicaResponse = openURL(createRelicaURL, createReplicaPOST, method="POST")
    print(f"Create reference feature service replica response:\n{createReplicaResponse}")
    # Get the new replicaId from the response
    replicaInfo = openURL(createReplicaResponse['URL'], method="GET")
    replicaId = replicaInfo["replicaID"]

    #  Create a replica on the target/hosted feature service in Enterprise using the replicaId
    createRelicaURL = f"{hostedFSEnt}/createReplica"
    createReplicaPOST = {"layers": 0,
                         "geometry": json.dumps({"ymin": 1862504.6910291165,"xmin": 1026685.3066850938,"ymax": 1872012.4922234491,"xmax": 1036478.2631490119}),
                         "syncModel": "perLayer",
                         "layerQueries": "",
                         "replicaOptions": json.dumps({"registerReplicaForServer":{ "refReplicaID": replicaId, "refLayerServerGens": [{"id": 0,"serverGen": serverGen,"serverSibGen": serverGen}]}}),
                         "targetType": "server",
                         "syncDirection": "bidirectional",
                         "async": "false",
                         "token": portaltoken}
    createReplicaResponse = openURL(createRelicaURL, createReplicaPOST, method="POST")
    print(f"Create target Replica response:\n{createReplicaResponse}")
    # Make sure the replica was created successfully
    if 'URL' not in createReplicaResponse and 'resultUrl' not in createReplicaResponse:
        print("Failed to ceate the hosted feature service replica.")
        sys.exit()

    # Write the new replica's Id to replicaId.txt
    writeFile("replicaId.txt", replicaId)

# --------------- SYNCHRONIZE REPLICA - 2 WAY ---------------

# PART 1 - Sync download on the source/reference feature service

# A - Get the generation of the last edits received by the target / hosted feature service
targetRepURL = f"{hostedFSEnt}/replicas/{replicaID}?f=json"
targetRepResponse = openURL(targetRepURL, {"token": portaltoken}, method="GET")
downloadGen = targetRepResponse["layerServerGens"][0]["serverSibGen"]

# B - Sync to download edits from the source/reference feature service
syncRepURL = f"{referenceFSEnt}/synchronizeReplica"
syncRepPOST = {"replicaID": replicaID,
               "syncDirection": "download",
               "syncLayers": json.dumps([{"id": 0,"serverGen": downloadGen,  "syncDirection": "download"}]),
               "dataFormat": "sqlite",
               "token": portaltoken}
response = openURL(syncRepURL, syncRepPOST, method="POST")
print(f"Sync Replicas Response:\n{response}")

# PART 2 - Sync bidirectional on the target/hosted feature service

# C - If edits to sync, upload file to target/hosted feature service ahd get uploadGen
uploadGen = response['layerServerGens'][0]['serverGen']
if response['responseType'] != 'esriReplicaResponseTypeNoEdits':

    # Get the delta file
    deltaFile = response['URL']

    # Upload the delta file
    uploadResp = uploadFile(hostedFSEnt, deltaFile)
    if uploadResp['success'] == True:
        editsUploadID = uploadResp['item']['itemID']
    else:
        print("Upload unsuccessful.")
        print(f"Upload Item Response:\n{uploadResp}")
else:
    editsUploadID = ""

# D - Get the generation of the last edits received by the source/reference feature service
sourceRepURL = f"{referenceFSEnt}/replicas/{replicaID}?f=json"
sourceRepResponse = openURL(targetRepURL, {"token": portaltoken}, method="GET")
downloadGen = sourceRepResponse["layerServerGens"][0]["serverSibGen"]

# E - Sync bidirectional on the target/hosted feature service
syncRepURL = f"{hostedFSEnt}/synchronizeReplica"
syncRepPOST = {"replicaID": replicaID,
               "syncDirection": "bidirectional",
               "syncLayers": json.dumps([{"id": 0, "serverGen": downloadGen, "serverSibGen": uploadGen, "syncDirection": "bidirectional"}]),
               "editsUploadID": editsUploadID,
               "editsUploadFormat": "sqlite",
               "dataFormat": "sqlite",
               "token": portaltoken}
response = openURL(syncRepURL, syncRepPOST, method="POST")
print(f"Sync Replicas Response:\n{response}")

# F - Exit if no edits to sync back to the source/reference feature service
if response['responseType'] == 'esriReplicaResponseTypeNoEdits':
    sys.exit(0)

# PART 3 - Sync upload on the source/reference feature service

# G - Upload delta file to source/reference feature service ahd get uploadGen
deltaFile = response['resultUrl']
uploadGen = response['layerServerGens'][0]['serverGen']
uploadResp = uploadFile(referenceFSEnt, deltaFile)
if uploadResp['success'] == True:
    editsUploadID = uploadResp['item']['itemID']
else:
    print("Upload unsuccessful.")
    print(f"Upload Item Response:\n{uploadResp}")

# H - Sync upload on the source/reference feature service
syncRepURL = f"{referenceFSEnt}/synchronizeReplica"
syncRepPOST = {"replicaID": replicaID,
               "syncDirection": "upload",
               "syncLayers": json.dumps([{"id": 0,"serverSibGen": uploadGen,  "syncDirection": "upload"}]),
               "editsUploadID": editsUploadID,
               "editsUploadFormat": "sqlite",
               "dataFormat": "sqlite",
               "token": portaltoken}
response = openURL(syncRepURL, syncRepPOST, method="POST")
print(f"Sync Replicas Response:\n{response}")
