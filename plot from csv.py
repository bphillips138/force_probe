#!/usr/bin/env python3
"""
Force vs Displacement Plotter
Loads CSV data and plots Force vs Position from force probe measurements
"""

import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
import sys
import os
from scipy import stats

# FILENAME TO LOAD - Change this to your CSV file, or set to None to choose from menu
FILENAME = None  # Set to None to show file selection menu

# CALIBRATION CONSTANTS
FORCE_CALIBRATION = 6386  # ADC counts per Newton
POSITION_CALIBRATION = 0.0025  # mm per step

# OUTLIER DETECTION SETTINGS
OUTLIER_METHOD = 'iqr'  # 'iqr' or 'zscore'
OUTLIER_THRESHOLD_IQR = 1.5  # IQR multiplier (1.5 is standard)
OUTLIER_THRESHOLD_ZSCORE = 3.0  # Z-score threshold
REMOVE_OUTLIERS = True  # Set to False to just identify outliers without removing them

def select_csv_file():
    """Let user select a CSV file from available options"""
    csv_files = [f for f in os.listdir('.') if f.endswith('.csv')]
    
    if not csv_files:
        print("No CSV files found in current directory!")
        return None
    
    print("Available CSV files:")
    print("-" * 40)
    for i, filename in enumerate(csv_files):
        print(f"{i + 1}    {filename}")
    print("-" * 40)
    print(f"{len(csv_files) + 1}    Process ALL CSV files (batch mode)")
    print(f"{len(csv_files) + 2}    Plot ALL CSV files on ONE plot (overlay)")
    print("-" * 40)
    
    while True:
        try:
            choice = input(f"Select file (1-{len(csv_files) + 2}) or Enter to cancel: ").strip()
            
            if choice == "":
                return None
            
            file_index = int(choice) - 1
            
            if file_index == len(csv_files):
                # User selected batch processing option
                return "BATCH_ALL"
            elif file_index == len(csv_files) + 1:
                # User selected overlay plotting option
                return "PLOT_OVERLAY"
            elif 0 <= file_index < len(csv_files):
                selected_file = csv_files[file_index]
                print(f"Selected: {selected_file}")
                return selected_file
            else:
                print(f"Please enter a number between 1 and {len(csv_files) + 2}")
                
        except ValueError:
            print("Please enter a valid number")

def detect_outliers(data, method='iqr', threshold_iqr=1.5, threshold_zscore=3.0):
    """
    Detect outliers in data using IQR or Z-score method
    
    Parameters:
    data: pandas Series or numpy array
    method: 'iqr' or 'zscore'
    threshold_iqr: IQR multiplier (1.5 is standard, 3.0 is more conservative)
    threshold_zscore: Z-score threshold (3.0 is standard)
    
    Returns:
    Boolean array where True indicates an outlier
    """
    data = np.array(data)
    
    if method == 'iqr':
        # IQR method
        Q1 = np.percentile(data, 25)
        Q3 = np.percentile(data, 75)
        IQR = Q3 - Q1
        lower_bound = Q1 - threshold_iqr * IQR
        upper_bound = Q3 + threshold_iqr * IQR
        outliers = (data < lower_bound) | (data > upper_bound)
        
    elif method == 'zscore':
        # Z-score method
        mean = np.mean(data)
        std = np.std(data)
        z_scores = np.abs((data - mean) / std)
        outliers = z_scores > threshold_zscore
        
    else:
        raise ValueError("Method must be 'iqr' or 'zscore'")
    
    return outliers

def remove_outliers_from_df(df, columns_to_check=['Force_N'], method='iqr', 
                           threshold_iqr=1.5, threshold_zscore=3.0, remove=True):
    """
    Remove or identify outliers from dataframe based on specified columns
    
    Parameters:
    df: pandas DataFrame
    columns_to_check: list of column names to check for outliers
    method: 'iqr' or 'zscore'
    threshold_iqr: IQR multiplier
    threshold_zscore: Z-score threshold
    remove: if True, remove outliers; if False, just mark them
    
    Returns:
    cleaned dataframe, outlier mask, statistics
    """
    outlier_mask = np.zeros(len(df), dtype=bool)
    
    # Check each column for outliers
    for col in columns_to_check:
        if col in df.columns:
            col_outliers = detect_outliers(df[col], method, threshold_iqr, threshold_zscore)
            outlier_mask = outlier_mask | col_outliers
    
    # Statistics
    total_points = len(df)
    outlier_count = np.sum(outlier_mask)
    outlier_percentage = (outlier_count / total_points) * 100
    
    print(f"Outlier detection ({method} method):")
    print(f"  Total points: {total_points}")
    print(f"  Outliers found: {outlier_count} ({outlier_percentage:.1f}%)")
    
    if remove and outlier_count > 0:
        df_clean = df[~outlier_mask].copy()
        print(f"  Outliers removed: {outlier_count}")
        print(f"  Remaining points: {len(df_clean)}")
    else:
        df_clean = df.copy()
        # Add outlier flag column
        df_clean['is_outlier'] = outlier_mask
        if outlier_count > 0:
            print(f"  Outliers marked but not removed")
    
    return df_clean, outlier_mask, {'total': total_points, 'outliers': outlier_count, 'percentage': outlier_percentage}

def load_force_data(filename=None):
    """Load force probe data from CSV file"""
    
    # If no filename provided, let user select
    if filename is None:
        filename = select_csv_file()
        if filename is None:
            return None
        
        # Check if user selected batch processing
        if filename == "BATCH_ALL":
            return "BATCH_ALL"
        
        # Check if user selected overlay plotting
        if filename == "PLOT_OVERLAY":
            return "PLOT_OVERLAY"
    
    if not os.path.exists(filename):
        print(f"Error: File '{filename}' not found!")
        return None
    
    try:
        # Try to load the CSV file
        df = pd.read_csv(filename)
        
        # Display basic info about the file
        print(f"Loaded: {filename}")
        print(f"Data shape: {df.shape}")
        print(f"Columns: {list(df.columns)}")
        print()
        
        # Check for expected columns
        if 'Position' not in df.columns or 'Force' not in df.columns:
            print("Error: CSV must have 'Position' and 'Force' columns")
            print("Available columns:", list(df.columns))
            return None
        
        # Remove any NaN values
        df_clean = df.dropna(subset=['Position', 'Force'])
        
        if len(df_clean) != len(df):
            print(f"Removed {len(df) - len(df_clean)} rows with missing data")
        
        # Convert to engineering units
        df_clean['Position_mm'] = df_clean['Position'] * POSITION_CALIBRATION
        df_clean['Force_N'] = df_clean['Force'] / FORCE_CALIBRATION
        
        # Zero the force readings (subtract minimum)
        force_offset = df_clean['Force_N'].min()
        df_clean['Force_N_zeroed'] = df_clean['Force_N'] - force_offset
        
        # Apply outlier detection if enabled
        if REMOVE_OUTLIERS:
            df_clean, outlier_mask, outlier_stats = remove_outliers_from_df(
                df_clean, 
                columns_to_check=['Force_N_zeroed'], 
                method=OUTLIER_METHOD,
                threshold_iqr=OUTLIER_THRESHOLD_IQR,
                threshold_zscore=OUTLIER_THRESHOLD_ZSCORE,
                remove=True
            )
        
        print(f"Data points: {len(df_clean)}")
        print(f"Position range: {df_clean['Position'].min()} to {df_clean['Position'].max()} steps")
        print(f"                {df_clean['Position_mm'].min():.2f} to {df_clean['Position_mm'].max():.2f} mm")
        print(f"Force range (raw): {df_clean['Force_N'].min():.3f} to {df_clean['Force_N'].max():.3f} N")
        print(f"Force range (zeroed): {df_clean['Force_N_zeroed'].min():.3f} to {df_clean['Force_N_zeroed'].max():.3f} N")
        print(f"Force offset applied: {force_offset:.3f} N")
        print()
        
        # Store filename in dataframe attributes for later use
        df_clean.attrs['filename'] = filename
        
        return df_clean
        
    except Exception as e:
        print(f"Error loading file: {e}")
        return None

def plot_force_displacement(df, filename):
    """Create force vs displacement plot"""
    
    # Create single plot with engineering units
    plt.figure(figsize=(12, 8))
    
    # Plot the data using zeroed force values
    plt.plot(df['Position_mm'], df['Force_N_zeroed'], 'b-', linewidth=1, alpha=0.7, label='Force vs Position')
    plt.plot(df['Position_mm'].iloc[0], df['Force_N_zeroed'].iloc[0], 'go', markersize=8, label='Start')
    plt.plot(df['Position_mm'].iloc[-1], df['Force_N_zeroed'].iloc[-1], 'ro', markersize=8, label='End')
    
    # Customize the plot
    plt.xlabel('Position (mm)', fontsize=12)
    plt.ylabel('Force (N)', fontsize=12)
    # Remove file extension from title
    title_name = filename.replace('.csv', '') if filename.endswith('.csv') else filename
    plt.title(f'Force vs Displacement - {title_name}', fontsize=14, fontweight='bold')
    plt.grid(True, alpha=0.3)
    
    # Position legend in upper right to avoid stats box
    plt.legend(loc='upper right')
    
    # Add statistics in upper left
    displacement_mm = abs(df['Position_mm'].max() - df['Position_mm'].min())
    force_offset = df['Force_N'].min()
    stats_text = f"""Data Points: {len(df)}
Total Displacement: {displacement_mm:.2f} mm
Max Force: {df['Force_N_zeroed'].max():.3f} N"""
    
    plt.text(0.02, 0.98, stats_text, transform=plt.gca().transAxes, 
             verticalalignment='top', bbox=dict(boxstyle='round', facecolor='lightblue', alpha=0.8))
    
    # Tight layout for better spacing
    plt.tight_layout()
    
    return plt

def analyze_data(df):
    """Provide basic analysis of the force data"""
    print("="*50)
    print("DATA ANALYSIS")
    print("="*50)
    
    # Basic statistics in engineering units
    displacement_mm = abs(df['Position_mm'].max() - df['Position_mm'].min())
    displacement_steps = abs(df['Position'].max() - df['Position'].min())
    force_offset = df['Force_N'].min()
    
    print(f"Total displacement: {displacement_steps} steps ({displacement_mm:.2f} mm)")
    print(f"Force statistics (zeroed, Newtons):")
    print(f"  Mean: {df['Force_N_zeroed'].mean():.3f} N")
    print(f"  Std Dev: {df['Force_N_zeroed'].std():.3f} N")
    print(f"  Max: {df['Force_N_zeroed'].max():.3f} N")
    print(f"  Min: {df['Force_N_zeroed'].min():.3f} N")
    print(f"  Range: {df['Force_N_zeroed'].max() - df['Force_N_zeroed'].min():.3f} N")
    print(f"  Offset applied: {force_offset:.3f} N")
    
    print(f"\nRaw ADC statistics:")
    print(f"  Mean: {df['Force'].mean():.0f} counts")
    print(f"  Max: {df['Force'].max()} counts")
    print(f"  Min: {df['Force'].min()} counts")
    print(f"  Range: {df['Force'].max() - df['Force'].min()} counts")
    
    # Find interesting points
    max_force_idx = df['Force_N_zeroed'].idxmax()
    min_force_idx = df['Force_N_zeroed'].idxmin()
    
    print(f"\nKey Points:")
    print(f"  Max force: {df['Force_N_zeroed'].max():.3f} N at position {df['Position_mm'].iloc[max_force_idx]:.2f} mm")
    print(f"  Min force: {df['Force_N_zeroed'].min():.3f} N at position {df['Position_mm'].iloc[min_force_idx]:.2f} mm")
    
    # Check for direction of motion
    if df['Position'].iloc[-1] > df['Position'].iloc[0]:
        direction = "Extending (positive direction)"
    else:
        direction = "Retracting (negative direction)"
    
    print(f"  Motion: {direction}")
    
    # Calculate approximate stiffness if there's significant force change
    force_range = df['Force_N_zeroed'].max() - df['Force_N_zeroed'].min()
    if force_range > 0.1:  # Only if force changes by more than 0.1N
        stiffness = force_range / displacement_mm  # N/mm
        print(f"  Approximate stiffness: {stiffness:.2f} N/mm")
    
    print(f"\nCalibration factors used:")
    print(f"  Force: {FORCE_CALIBRATION:.1f} ADC counts per Newton")
    print(f"  Position: {POSITION_CALIBRATION} mm per step")
    print("="*50)

def process_all_csv_files():
    """Process all CSV files in the current directory and save plots"""
    csv_files = [f for f in os.listdir('.') if f.endswith('.csv')]
    
    if not csv_files:
        print("No CSV files found in current directory!")
        return
    
    print(f"Found {len(csv_files)} CSV files to process:")
    for filename in csv_files:
        print(f"  - {filename}")
    print()
    
    successful_plots = 0
    failed_plots = 0
    
    for i, filename in enumerate(csv_files, 1):
        print(f"Processing {i}/{len(csv_files)}: {filename}")
        print("-" * 50)
        
        try:
            # Load the data
            df = load_force_data(filename)
            
            if df is None:
                print(f"Failed to load {filename}, skipping...")
                failed_plots += 1
                continue
            
            # Analyze the data (brief version for batch mode)
            displacement_mm = abs(df['Position_mm'].max() - df['Position_mm'].min())
            print(f"Summary: {len(df)} points, {displacement_mm:.2f} mm displacement, "
                  f"{df['Force_N_zeroed'].max():.3f} N max force")
            
            # Create the plot
            plt = plot_force_displacement(df, filename)
            
            # Save the plot with the same name as CSV file
            save_filename = filename.replace('.csv', '_plot.png')
            plt.savefig(save_filename, dpi=300, bbox_inches='tight')
            plt.close()  # Close the plot to free memory
            
            print(f"Plot saved as: {save_filename}")
            successful_plots += 1
            
        except Exception as e:
            print(f"Error processing {filename}: {e}")
            failed_plots += 1
        
        print()  # Add blank line between files
    
    print("="*50)
    print("BATCH PROCESSING COMPLETE")
    print("="*50)
    print(f"Total files processed: {len(csv_files)}")
    print(f"Successful plots: {successful_plots}")
    print(f"Failed plots: {failed_plots}")
    print("="*50)

def plot_all_csv_overlay():
    """Plot all CSV files on a single plot with different colors"""
    csv_files = [f for f in os.listdir('.') if f.endswith('.csv')]
    
    if not csv_files:
        print("No CSV files found in current directory!")
        return
    
    print(f"Found {len(csv_files)} CSV files to plot:")
    for filename in csv_files:
        print(f"  - {filename}")
    print()
    
    # Create the plot
    plt.figure(figsize=(14, 10))
    
    # Define a color cycle for different files
    colors = plt.cm.tab10(np.linspace(0, 1, min(len(csv_files), 10)))
    if len(csv_files) > 10:
        # If more than 10 files, use a larger colormap
        colors = plt.cm.tab20(np.linspace(0, 1, min(len(csv_files), 20)))
    
    successful_plots = 0
    failed_plots = 0
    all_displacements = []
    all_forces = []
    
    for i, filename in enumerate(csv_files):
        print(f"Loading {i+1}/{len(csv_files)}: {filename}")
        
        try:
            # Load the data quietly for overlay mode
            # Temporarily disable outlier removal output
            original_remove_outliers = REMOVE_OUTLIERS
            
            # Load CSV file
            if not os.path.exists(filename):
                print(f"  Error: File '{filename}' not found!")
                failed_plots += 1
                continue
            
            df = pd.read_csv(filename)
            
            # Check for expected columns
            if 'Position' not in df.columns or 'Force' not in df.columns:
                print(f"  Error: {filename} missing 'Position' or 'Force' columns")
                failed_plots += 1
                continue
            
            # Remove any NaN values
            df_clean = df.dropna(subset=['Position', 'Force'])
            
            # Convert to engineering units
            df_clean['Position_mm'] = df_clean['Position'] * POSITION_CALIBRATION
            df_clean['Force_N'] = df_clean['Force'] / FORCE_CALIBRATION
            
            # Zero the force readings (subtract minimum)
            force_offset = df_clean['Force_N'].min()
            df_clean['Force_N_zeroed'] = df_clean['Force_N'] - force_offset
            
            # Apply outlier detection if enabled (quietly)
            if REMOVE_OUTLIERS:
                outlier_mask = np.zeros(len(df_clean), dtype=bool)
                col_outliers = detect_outliers(df_clean['Force_N_zeroed'], OUTLIER_METHOD, 
                                             OUTLIER_THRESHOLD_IQR, OUTLIER_THRESHOLD_ZSCORE)
                outlier_mask = outlier_mask | col_outliers
                
                if np.sum(outlier_mask) > 0:
                    df_clean = df_clean[~outlier_mask].copy()
            
            # Plot this file's data
            color = colors[i % len(colors)]
            label = filename.replace('.csv', '') if filename.endswith('.csv') else filename
            
            plt.plot(df_clean['Position_mm'], df_clean['Force_N_zeroed'], 
                    color=color, linewidth=1.5, alpha=0.8, label=label)
            
            # Collect data for overall statistics
            all_displacements.extend(df_clean['Position_mm'])
            all_forces.extend(df_clean['Force_N_zeroed'])
            
            successful_plots += 1
            print(f"  Added to plot: {len(df_clean)} points, "
                  f"{abs(df_clean['Position_mm'].max() - df_clean['Position_mm'].min()):.2f} mm range")
            
        except Exception as e:
            print(f"Error loading {filename}: {e}")
            failed_plots += 1
    
    if successful_plots == 0:
        print("No files were successfully loaded!")
        return
    
    # Customize the plot
    plt.xlabel('Position (mm)', fontsize=12)
    plt.ylabel('Force (N)', fontsize=12)
    plt.title('Force vs Displacement - All Files Overlay', fontsize=14, fontweight='bold')
    plt.grid(True, alpha=0.3)
    
    # Add legend - position it to avoid overlapping with data
    if successful_plots <= 8:
        plt.legend(loc='best', fontsize=10)
    else:
        # For many files, put legend outside the plot
        plt.legend(bbox_to_anchor=(1.05, 1), loc='upper left', fontsize=9)
    
    # Add statistics in upper left
    all_displacements = np.array(all_displacements)
    all_forces = np.array(all_forces)
    displacement_range = all_displacements.max() - all_displacements.min()
    force_max = all_forces.max()
    
    stats_text = f"""Files Plotted: {successful_plots}
Total Position Range: {displacement_range:.2f} mm
Max Force (all files): {force_max:.3f} N"""
    
    plt.text(0.02, 0.98, stats_text, transform=plt.gca().transAxes, 
             verticalalignment='top', bbox=dict(boxstyle='round', facecolor='lightgreen', alpha=0.8))
    
    # Adjust layout to accommodate legend if needed
    if successful_plots > 8:
        plt.tight_layout()
        plt.subplots_adjust(right=0.75)
    else:
        plt.tight_layout()
    
    # Save the overlay plot
    save_filename = 'force_displacement_overlay.png'
    plt.savefig(save_filename, dpi=300, bbox_inches='tight')
    print(f"\nOverlay plot saved as: {save_filename}")
    
    # Show summary
    print(f"\nOverlay plot summary:")
    print(f"  Files successfully plotted: {successful_plots}")
    print(f"  Files failed: {failed_plots}")
    print(f"  Combined position range: {displacement_range:.2f} mm")
    print(f"  Maximum force across all files: {force_max:.3f} N")
    
    # Show the plot
    print("Displaying overlay plot... Close the plot window to exit.")
    plt.show()

def main():
    print("Force vs Displacement Plotter")
    print("=" * 35)
    
    # Determine which file to load
    if FILENAME is not None:
        # Use specified filename
        df = load_force_data(FILENAME)
        plot_filename = FILENAME
        
        if df is None:
            print("\nTo use this plotter:")
            print("1. Edit the FILENAME variable at the top of this script")
            print("2. Make sure your CSV file has 'Position' and 'Force' columns")
            return
        
        # Analyze the data
        analyze_data(df)
        
        # Create the plot
        plt = plot_force_displacement(df, plot_filename)
        
        # Save the plot
        save_filename = plot_filename.replace('.csv', '_plot.png')
        plt.savefig(save_filename, dpi=300, bbox_inches='tight')
        print(f"Plot saved as: {save_filename}")
        
        # Show the plot
        print("Displaying plot... Close the plot window to exit.")
        plt.show()
        
    else:
        # Let user select from menu
        selection = load_force_data()
        
        if selection is None:
            return
        
        # Check if user selected batch processing
        if selection == "BATCH_ALL":
            process_all_csv_files()
            return
        
        # Check if user selected overlay plotting
        if selection == "PLOT_OVERLAY":
            plot_all_csv_overlay()
            return
        
        # Handle single file selection
        df = selection
        plot_filename = df.attrs.get('filename', 'Selected File')
        
        # Analyze the data
        analyze_data(df)
        
        # Create the plot
        plt = plot_force_displacement(df, plot_filename)
        
        # Save the plot
        save_filename = plot_filename.replace('.csv', '_plot.png')
        plt.savefig(save_filename, dpi=300, bbox_inches='tight')
        print(f"Plot saved as: {save_filename}")
        
        # Show the plot
        print("Displaying plot... Close the plot window to exit.")
        plt.show()

if __name__ == "__main__":
    main()