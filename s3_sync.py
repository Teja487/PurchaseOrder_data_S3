"""
AWS S3 Sync Tool - Local and Google Drive Support
Syncs files from local folders or Google Drive to S3 bucket
Skips files that already exist in S3
"""

import os
import boto3
from pathlib import Path
from dotenv import load_dotenv
from typing import List, Dict
from google_drive_handler import GoogleDriveHandler

# Load environment variables from .env file
load_dotenv()


class S3Sync:
    """Class to handle syncing files and folders to AWS S3"""
    
    def __init__(self):
        """Initialize S3 client with AWS credentials from .env"""
        self.aws_access_key = os.getenv('AWS_ACCESS_KEY_ID')
        self.aws_secret_key = os.getenv('AWS_SECRET_ACCESS_KEY')
        self.aws_region = os.getenv('AWS_REGION', 'us-east-1')
        self.bucket_name = os.getenv('S3_BUCKET_NAME')
        self.local_folder = os.getenv('LOCAL_FOLDER_PATH')
        self.google_drive_folder = os.getenv('GOOGLE_DRIVE_FOLDER_NAME')
        self.s3_prefix = os.getenv('S3_FOLDER_PREFIX', '')
        self.sync_source = os.getenv('SYNC_SOURCE', 'local').lower()  # 'local' or 'google_drive'
        
        # Validate required environment variables
        self._validate_config()
        
        # Initialize S3 client
        self.s3_client = boto3.client(
            's3',
            aws_access_key_id=self.aws_access_key,
            aws_secret_access_key=self.aws_secret_key,
            region_name=self.aws_region
        )
        
        # Initialize Google Drive handler if needed
        self.drive_handler = None
        if self.sync_source == 'google_drive':
            self.drive_handler = GoogleDriveHandler()
        
        # Track statistics
        self.files_uploaded = 0
        self.files_skipped = 0
        
    def _validate_config(self):
        """Validate that all required configuration is present"""
        required_vars = {
            'AWS_ACCESS_KEY_ID': self.aws_access_key,
            'AWS_SECRET_ACCESS_KEY': self.aws_secret_key,
            'S3_BUCKET_NAME': self.bucket_name,
        }
        
        missing_vars = [key for key, value in required_vars.items() if not value]
        
        if missing_vars:
            raise ValueError(
                f"Missing required environment variables: {', '.join(missing_vars)}\n"
                "Please check your .env file and ensure all required variables are set."
            )
        
        # Validate source-specific requirements
        if self.sync_source == 'local':
            if not self.local_folder:
                raise ValueError("LOCAL_FOLDER_PATH is required when SYNC_SOURCE=local")
            if not os.path.exists(self.local_folder):
                raise ValueError(f"Local folder does not exist: {self.local_folder}")
            if not os.path.isdir(self.local_folder):
                raise ValueError(f"Local path is not a directory: {self.local_folder}")
        
        elif self.sync_source == 'google_drive':
            if not self.google_drive_folder:
                raise ValueError("GOOGLE_DRIVE_FOLDER_NAME is required when SYNC_SOURCE=google_drive")
        
        else:
            raise ValueError(f"Invalid SYNC_SOURCE: {self.sync_source}. Must be 'local' or 'google_drive'")
    
    def _s3_object_exists(self, s3_key: str) -> bool:
        """Check if an object exists in S3 bucket"""
        try:
            self.s3_client.head_object(Bucket=self.bucket_name, Key=s3_key)
            return True
        except self.s3_client.exceptions.NoSuchKey:
            return False
        except Exception as e:
            print(f"Error checking S3 object {s3_key}: {str(e)}")
            return False
    
    def _build_s3_key(self, relative_path: str) -> str:
        """Build the S3 key from relative file path"""
        # Convert to forward slashes for S3
        s3_relative_path = relative_path.replace('\\', '/')
        
        if self.s3_prefix:
            s3_key = f"{self.s3_prefix}/{s3_relative_path}"
        else:
            s3_key = s3_relative_path
        
        return s3_key
    
    def _upload_file_from_path(self, local_file_path: str, s3_key: str) -> bool:
        """Upload file from local path to S3"""
        try:
            self.s3_client.upload_file(local_file_path, self.bucket_name, s3_key)
            print(f"✓ Uploaded: {s3_key}")
            self.files_uploaded += 1
            return True
        except Exception as e:
            print(f"✗ Failed to upload {s3_key}: {str(e)}")
            return False
    
    def _upload_file_content(self, file_content: bytes, s3_key: str) -> bool:
        """Upload file content to S3"""
        try:
            self.s3_client.put_object(
                Bucket=self.bucket_name,
                Key=s3_key,
                Body=file_content
            )
            print(f"✓ Uploaded: {s3_key}")
            self.files_uploaded += 1
            return True
        except Exception as e:
            print(f"✗ Failed to upload {s3_key}: {str(e)}")
            return False
    
    def sync_from_local(self) -> None:
        """Sync files from local folder to S3"""
        print(f"\n{'='*60}")
        print(f"Starting S3 Sync from Local Folder")
        print(f"{'='*60}")
        print(f"Local Folder: {self.local_folder}")
        print(f"S3 Bucket: {self.bucket_name}")
        print(f"S3 Prefix: {self.s3_prefix if self.s3_prefix else '(root)'}")
        print(f"{'='*60}\n")
        
        try:
            # Walk through local folder structure
            for root, dirs, files in os.walk(self.local_folder):
                # Calculate relative path
                relative_root = os.path.relpath(root, self.local_folder)
                
                # Handle files in current directory
                for file in files:
                    local_file_path = os.path.join(root, file)
                    
                    # Build relative path
                    if relative_root == '.':
                        relative_path = file
                    else:
                        relative_path = os.path.join(relative_root, file)
                    
                    # Build S3 key
                    s3_key = self._build_s3_key(relative_path)
                    
                    # Check if file exists in S3
                    if self._s3_object_exists(s3_key):
                        print(f"→ Skipped (exists): {s3_key}")
                        self.files_skipped += 1
                    else:
                        # Upload file
                        self._upload_file_from_path(local_file_path, s3_key)
            
            # Print summary
            self._print_summary()
            
        except Exception as e:
            print(f"Error during sync: {str(e)}")
            raise
    
    def sync_from_google_drive(self) -> None:
        """Sync files from Google Drive to S3"""
        print(f"\n{'='*60}")
        print(f"Starting S3 Sync from Google Drive")
        print(f"{'='*60}")
        print(f"Google Drive Folders: {self.google_drive_folder}")
        print(f"S3 Bucket: {self.bucket_name}")
        print(f"S3 Prefix: {self.s3_prefix if self.s3_prefix else '(root)'}")
        print(f"{'='*60}\n")
        
        try:
            # Parse comma-separated folder names
            folder_names = [name.strip() for name in self.google_drive_folder.split(',')]
            
            # Get folder structures from Google Drive
            print(f"Retrieving {len(folder_names)} folder(s) from Google Drive...")
            folders_data = self.drive_handler.get_multiple_folders(folder_names)
            
            # Process each folder
            for folder_data in folders_data:
                self._sync_single_folder(folder_data)
            
            # Print summary
            self._print_summary()
            
        except Exception as e:
            print(f"Error during sync: {str(e)}")
            raise
    
    def _sync_single_folder(self, folder_data: Dict) -> None:
        """
        Sync a single Google Drive folder to S3
        
        Args:
            folder_data: Dictionary containing folder info and contents
        """
        folder_name = folder_data['name']
        print(f"\n▶ Processing folder: {folder_name}")
        print(f"-" * 60)
        
        # Flatten the structure to get all files
        all_files = self.drive_handler.flatten_structure(folder_data['contents'])
        
        print(f"Found {len(all_files)} files in {folder_name}\n")
        
        # Process each file
        for file_info in all_files:
            file_path = file_info['path']
            file_id = file_info['id']
            
            # Build S3 key with folder name in path
            # e.g., uploads/data/DELHI/file.pdf or uploads/data/NOIDA/file.pdf
            relative_path = f"{folder_name}/{file_path}"
            s3_key = self._build_s3_key(relative_path)
            
            # Check if file exists in S3
            if self._s3_object_exists(s3_key):
                print(f"→ Skipped (exists): {s3_key}")
                self.files_skipped += 1
            else:
                # Download file from Google Drive
                print(f"⇓ Downloading: {file_path}")
                file_content = self.drive_handler.download_file(file_id, file_info['name'])
                
                if file_content:
                    # Upload to S3
                    self._upload_file_content(file_content, s3_key)
                else:
                    print(f"✗ Failed to download: {file_path}")
    
    def sync(self) -> None:
        """Main sync function - routes to appropriate sync method"""
        if self.sync_source == 'local':
            self.sync_from_local()
        elif self.sync_source == 'google_drive':
            self.sync_from_google_drive()
    
    def _print_summary(self) -> None:
        """Print sync summary statistics"""
        total = self.files_uploaded + self.files_skipped
        print(f"\n{'='*60}")
        print(f"Sync Complete!")
        print(f"{'='*60}")
        print(f"Files Uploaded: {self.files_uploaded}")
        print(f"Files Skipped (already exist): {self.files_skipped}")
        print(f"Total Files Processed: {total}")
        print(f"{'='*60}\n")
    
    def list_s3_contents(self, prefix: str = None) -> None:
        """List all contents in S3 bucket (optional, for verification)"""
        prefix = prefix or self.s3_prefix
        
        try:
            paginator = self.s3_client.get_paginator('list_objects_v2')
            pages = paginator.paginate(Bucket=self.bucket_name, Prefix=prefix)
            
            print(f"\nContents of {self.bucket_name}/{prefix}:")
            print(f"{'='*60}")
            
            for page in pages:
                if 'Contents' in page:
                    for obj in page['Contents']:
                        key = obj['Key']
                        size = obj['Size']
                        print(f"  {key} ({size} bytes)")
                else:
                    print("  (empty)")
            
            print(f"{'='*60}\n")
        except Exception as e:
            print(f"Error listing S3 contents: {str(e)}")


def main():
    """Main entry point"""
    try:
        # Create S3Sync instance and perform sync
        syncer = S3Sync()
        syncer.sync()
        
        # Optional: List S3 contents after sync
        print("Listing S3 contents after sync:")
        syncer.list_s3_contents()
        
    except ValueError as e:
        print(f"Configuration Error: {str(e)}")
        return 1
    except Exception as e:
        print(f"Error: {str(e)}")
        return 1
    
    return 0


if __name__ == "__main__":
    exit(main())
