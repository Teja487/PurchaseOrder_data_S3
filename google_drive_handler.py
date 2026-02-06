"""
Google Drive Handler
Handles authentication and file operations with Google Drive
Supports both OAuth 2.0 and Service Account authentication
"""
import os
import pickle
from typing import List, Dict, Optional
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials as OAuthCredentials
from google.oauth2 import service_account
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient import discovery
from io import BytesIO


class GoogleDriveHandler:
    """Handle Google Drive operations"""
    
    # Required scopes for Google Drive access
    SCOPES = ['https://www.googleapis.com/auth/drive.readonly']
    
    def __init__(self, credentials_file: str = 'credentials.json', 
                 service_account_file: str = 'service-account.json',
                 token_file: str = 'token.pickle',
                 use_service_account: bool = True):
        """
        Initialize Google Drive handler
        
        Args:
            credentials_file: Path to OAuth credentials.json
            service_account_file: Path to Service Account JSON
            token_file: Path to store cached OAuth token
            use_service_account: Whether to use Service Account (True) or OAuth (False)
        """
        self.credentials_file = credentials_file
        self.service_account_file = service_account_file
        self.token_file = token_file
        self.use_service_account = use_service_account
        self.creds = None
        self.service = None
        
        self._authenticate()
    
    def _authenticate(self):
        """Authenticate with Google Drive using Service Account or OAuth 2.0"""
        if self.use_service_account:
            self._authenticate_service_account()
        else:
            self._authenticate_oauth()
    
    def _authenticate_service_account(self):
        """Authenticate using Service Account"""
        try:
            if not os.path.exists(self.service_account_file):
                raise FileNotFoundError(
                    f"Service account file not found: {self.service_account_file}\n"
                    "Please download it from Google Cloud Console and save as 'service-account.json'"
                )
            
            # Load service account credentials
            self.creds = service_account.Credentials.from_service_account_file(
                self.service_account_file,
                scopes=self.SCOPES
            )
            
            # Build the Drive service
            self.service = discovery.build('drive', 'v3', credentials=self.creds)
            print(f"✓ Authenticated with Service Account: {self.creds.service_account_email}")
            
        except Exception as e:
            print(f"✗ Service Account authentication failed: {str(e)}")
            raise
    
    def _authenticate_oauth(self):
        """Authenticate with Google Drive using OAuth 2.0"""
        # Load cached token if exists
        if os.path.exists(self.token_file):
            with open(self.token_file, 'rb') as token:
                self.creds = pickle.load(token)
        
        # Authenticate if needed
        if not self.creds or not self.creds.valid:
            if self.creds and self.creds.expired and self.creds.refresh_token:
                self.creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(
                    self.credentials_file, self.SCOPES)
                self.creds = flow.run_local_server(port=0)
            
            # Save token for future runs
            with open(self.token_file, 'wb') as token:
                pickle.dump(self.creds, token)
        
        # Build the Drive service
        self.service = discovery.build('drive', 'v3', credentials=self.creds)
    
    def get_folder_structure(self, folder_name: str) -> Dict:
        """
        Get folder structure and contents from Google Drive
        
        Args:
            folder_name: Name of the folder to search for
            
        Returns:
            Dictionary containing folder info and contents
        """
        # Find folder by name
        query = f"name='{folder_name}' and mimeType='application/vnd.google-apps.folder' and trashed=false"
        results = self.service.files().list(
            q=query,
            spaces='drive',
            fields='files(id, name)',
            pageSize=10
        ).execute()
        
        folders = results.get('files', [])
        if not folders:
            raise ValueError(f"Folder '{folder_name}' not found in Google Drive")
        
        # Use the first match
        folder_id = folders[0]['id']
        return {
            'id': folder_id,
            'name': folder_name,
            'contents': self._get_folder_contents(folder_id)
        }
    
    def get_multiple_folders(self, folder_names: List[str]) -> List[Dict]:
        """
        Get folder structures for multiple folders from Google Drive
        
        Args:
            folder_names: List of folder names to search for
            
        Returns:
            List of dictionaries containing folder info and contents
        """
        folders_data = []
        for folder_name in folder_names:
            try:
                folder_data = self.get_folder_structure(folder_name)
                folders_data.append(folder_data)
                print(f"✓ Found folder: {folder_name}")
            except ValueError as e:
                print(f"✗ {str(e)}")
        
        if not folders_data:
            raise ValueError("No folders found in Google Drive")
        
        return folders_data
    
    def _get_folder_contents(self, folder_id: str, path: str = '') -> List[Dict]:
        """
        Recursively get all files and folders in a folder
        
        Args:
            folder_id: ID of the folder to get contents from
            path: Current path for building file paths
            
        Returns:
            List of dictionaries containing file/folder info
        """
        try:
            query = f"'{folder_id}' in parents and trashed=false"
            results = self.service.files().list(
                q=query,
                spaces='drive',
                fields='files(id, name, mimeType)',
                pageSize=1000
            ).execute()
            
            items = results.get('files', [])
            contents = []
            
            for item in items:
                item_path = f"{path}/{item['name']}" if path else item['name']
                
                if item['mimeType'] == 'application/vnd.google-apps.folder':
                    # Recursively get contents of subfolders
                    subfolder_contents = self._get_folder_contents(item['id'], item_path)
                    contents.extend(subfolder_contents)
                else:
                    # Add file to contents
                    contents.append({
                        'id': item['id'],
                        'name': item['name'],
                        'path': item_path,
                        'mimeType': item['mimeType']
                    })
            
            return contents
        except Exception as e:
            print(f"Error getting folder contents: {str(e)}")
            return []
    
    def download_file(self, file_id: str, file_name: str) -> Optional[bytes]:
        """
        Download file content from Google Drive
        
        Args:
            file_id: ID of the file to download
            file_name: Name of the file
            
        Returns:
            File content as bytes, or None if download failed
        """
        try:
            request = self.service.files().get_media(fileId=file_id)
            file_content = request.execute()
            return file_content
        except Exception as e:
            print(f"Error downloading file {file_name}: {str(e)}")
            return None
    
    def flatten_structure(self, contents: List[Dict], prefix: str = '') -> List[Dict]:
        """
        Flatten nested structure to list of files
        
        Args:
            contents: List of file dictionaries from _get_folder_contents
            prefix: Prefix to add to all paths
            
        Returns:
            Flattened list of files with paths
        """
        flattened = []
        for item in contents:
            if prefix:
                item['path'] = f"{prefix}/{item['path']}"
            flattened.append(item)
        return flattened
