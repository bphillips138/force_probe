#!/usr/bin/env python3
"""
Force Probe Data Logger
Automatically connects to STM32 and streams position/force data
Simple workflow: Stream data → Ctrl+C to pause → Save sample → Resume
"""

import serial
import serial.tools.list_ports
import time
import csv
import sys
import os
from datetime import datetime

class ForceProbeLogger:
    def __init__(self, log_to_file=True):
        self.serial_port = None
        self.log_to_file = log_to_file
        self.csv_file = None
        self.csv_writer = None
        self.current_filename = None
        
        # Data buffer for current sample
        self.current_sample = []
        self.sample_count = 0
        
    def find_stm32_port(self):
        """Automatically find the STM32 serial port"""
        print("Scanning for STM32 device...")
        
        # Common STM32 USB VID:PID combinations
        stm32_identifiers = [
            "0483:374B",  # STM32 ST-Link
            "0483:3748",  # STM32 ST-Link/V2
            "0483:374A",  # STM32 ST-Link
            "STM32",      # Device description
            "STMicroelectronics",  # Manufacturer
        ]
        
        ports = serial.tools.list_ports.comports()
        
        for port in ports:
            port_info = f"{port.vid:04X}:{port.pid:04X}" if port.vid and port.pid else ""
            description = port.description.upper()
            manufacturer = port.manufacturer.upper() if port.manufacturer else ""
            
            print(f"Found port: {port.device} - {port.description}")
            print(f"  VID:PID = {port_info}")
            print(f"  Manufacturer = {port.manufacturer}")
            
            # Check if this port matches STM32 identifiers
            for identifier in stm32_identifiers:
                if (identifier in port_info or 
                    identifier.upper() in description or 
                    identifier.upper() in manufacturer):
                    print(f"✓ STM32 device found on {port.device}")
                    return port.device
        
        # If no automatic detection, list all ports and let user choose
        print("\nNo STM32 device auto-detected. Available ports:")
        for i, port in enumerate(ports):
            print(f"{i}: {port.device} - {port.description}")
        
        if not ports:
            print("No serial ports found!")
            return None
            
        try:
            choice = input(f"\nEnter port number (0-{len(ports)-1}) or press Enter for {ports[0].device}: ")
            if choice.strip() == "":
                return ports[0].device
            else:
                return ports[int(choice)].device
        except (ValueError, IndexError):
            print("Invalid selection")
            return None
    
    def connect(self, port=None, baudrate=115200):
        """Connect to the specified port or auto-detect"""
        if port is None:
            port = self.find_stm32_port()
        
        if port is None:
            print("No port specified or found")
            return False
        
        try:
            print(f"Connecting to {port} at {baudrate} baud...")
            self.serial_port = serial.Serial(
                port=port,
                baudrate=baudrate,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=1,
                xonxoff=False,
                rtscts=False,
                dsrdtr=False
            )
            
            # Wait for connection to stabilize
            time.sleep(2)
            
            # Clear any pending data
            self.serial_port.flushInput()
            
            print(f"✓ Connected to {port}")
            
            # Setup CSV logging if requested
            if self.log_to_file:
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                filename = f"force_probe_session_{timestamp}.csv"
                self.current_filename = filename
                self.csv_file = open(filename, 'w', newline='')
                self.csv_writer = csv.writer(self.csv_file)
                self.csv_writer.writerow(['Sample', 'Timestamp', 'Position', 'Force', 'Raw_Line'])
                print(f"✓ Session log: {filename}")
            
            return True
            
        except serial.SerialException as e:
            print(f"Failed to connect to {port}: {e}")
            return False
    
    def parse_data_line(self, line):
        """Parse a data line from the STM32"""
        line = line.strip()
        
        # Skip comment lines that start with #
        if line.startswith('#'):
            return None, None, 'comment'
        
        # Try to parse position,force format
        try:
            parts = line.split(',')
            if len(parts) >= 2:
                position = int(parts[0])
                force = int(parts[1])
                return position, force, 'data'
        except (ValueError, IndexError):
            pass
        
        return None, None, 'unknown'
    
    def save_current_sample(self, sample_name=None):
        """Save the current sample data"""
        if not self.current_sample:
            print("No data collected for current sample!")
            return False
        
        if sample_name is None:
            default_name = f"sample_{self.sample_count + 1}_{datetime.now().strftime('%H%M%S')}.csv"
            sample_name = input(f"Sample filename (Enter for '{default_name}'): ").strip()
            if not sample_name:
                sample_name = default_name
        
        # Add .csv extension if not present
        if not sample_name.lower().endswith('.csv'):
            sample_name += '.csv'
        
        # Check if file exists
        if os.path.exists(sample_name):
            overwrite = input(f"File '{sample_name}' exists. Overwrite? (y/N): ").lower()
            if overwrite != 'y':
                print("Save cancelled.")
                return False
        
        try:
            with open(sample_name, 'w', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(['Timestamp', 'Position', 'Force', 'Raw_Line'])
                
                for row in self.current_sample:
                    # Remove the sample number from session log format
                    writer.writerow(row[1:])  # Skip the first column (sample number)
                
            print(f"✓ Saved {len(self.current_sample)} data points to {sample_name}")
            self.sample_count += 1
            return True
            
        except Exception as e:
            print(f"Error saving file: {e}")
            return False
    
    def clear_current_sample(self):
        """Clear current sample buffer"""
        data_points = len(self.current_sample)
        self.current_sample.clear()
        print(f"✓ Cleared current sample ({data_points} points)")
    
    def show_pause_menu(self):
        """Show the pause menu and handle user input"""
        print("\n" + "="*60)
        print("PAUSED - Current Sample Status")
        print("="*60)
        print(f"Data points collected: {len(self.current_sample)}")
        print(f"Samples saved this session: {self.sample_count}")
        
        if self.current_sample:
            first_point = self.current_sample[0]
            last_point = self.current_sample[-1]
            print(f"Position range: {first_point[2]} to {last_point[2]}")
            print(f"Force range: {min(row[3] for row in self.current_sample)} to {max(row[3] for row in self.current_sample)}")
        
        print("\nOptions:")
        print("s - Save current sample and clear buffer")
        print("c - Clear current sample buffer (discard data)")
        print("r - Resume data collection")
        print("q - Quit program")
        print("="*60)
        
        while True:
            choice = input("Your choice: ").strip().lower()
            
            if choice == 's':
                if self.save_current_sample():
                    self.clear_current_sample()
                    print("\nReady for next sample!")
                return True  # Continue
                
            elif choice == 'c':
                confirm = input("Are you sure you want to discard current data? (y/N): ").lower()
                if confirm == 'y':
                    self.clear_current_sample()
                    print("\nReady for next sample!")
                return True  # Continue
                
            elif choice == 'r':
                print("\nResuming data collection...")
                return True  # Continue
                
            elif choice == 'q':
                if self.current_sample:
                    save_before_quit = input(f"Save current sample ({len(self.current_sample)} points) before quitting? (y/N): ").lower()
                    if save_before_quit == 'y':
                        self.save_current_sample()
                return False  # Quit
                
            else:
                print("Invalid choice. Please enter s, c, r, or q.")
    
    def stream_data(self):
        """Main data streaming loop"""
        if not self.serial_port:
            print("Not connected to any device")
            return
        
        print("\nStarting data collection...")
        print("Press Ctrl+C anytime to pause and access save options")
        print("Format: [Timestamp] Position, Force")
        print("-" * 60)
        
        try:
            while True:
                if self.serial_port.in_waiting > 0:
                    try:
                        # Read line
                        line = self.serial_port.readline().decode('utf-8', errors='ignore').strip()
                        
                        if not line:
                            continue
                        
                        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
                        
                        # Parse the line
                        position, force, line_type = self.parse_data_line(line)
                        
                        if line_type == 'comment':
                            # Print status messages
                            print(f"[{timestamp}] STATUS: {line[1:].strip()}")
                            
                        elif line_type == 'data' and position is not None:
                            # Print data
                            print(f"[{timestamp}] POS: {position:6d}, FORCE: {force:8d}")
                            
                            # Add to current sample
                            sample_data = [self.sample_count + 1, timestamp, position, force, line]
                            self.current_sample.append(sample_data)
                            
                            # Log to session CSV
                            if self.csv_writer:
                                self.csv_writer.writerow(sample_data)
                                self.csv_file.flush()
                                
                        else:
                            # Print unknown lines for debugging
                            print(f"[{timestamp}] RAW: {line}")
                    
                    except UnicodeDecodeError:
                        # Skip lines that can't be decoded
                        continue
                
                else:
                    # No data available, short sleep
                    time.sleep(0.01)
                    
        except KeyboardInterrupt:
            print("\n")
            # Show pause menu
            continue_running = self.show_pause_menu()
            if continue_running:
                # Resume data collection
                self.stream_data()
            else:
                print("Exiting...")
        except Exception as e:
            print(f"\nError during streaming: {e}")
        finally:
            self.disconnect()
    
    def disconnect(self):
        """Clean up and disconnect"""
        if self.serial_port and self.serial_port.is_open:
            self.serial_port.close()
            print("Serial port closed")
        
        if self.csv_file:
            self.csv_file.close()
            print(f"Session log saved: {self.current_filename}")
        
        print(f"Session complete. {self.sample_count} samples saved.")

def main():
    print("Force Probe Data Logger - Sample-by-Sample")
    print("=" * 45)
    print("Workflow:")
    print("1. Run test (move probe through steps)")
    print("2. Press Ctrl+C to pause") 
    print("3. Save current sample")
    print("4. Change sample and resume")
    print("=" * 45)
    
    # Configuration
    log_to_file = '--no-log' not in sys.argv
    
    # Create logger instance
    logger = ForceProbeLogger(log_to_file=log_to_file)
    
    # Connect to device
    if logger.connect():
        logger.stream_data()
    else:
        print("Failed to connect to device")
        sys.exit(1)

if __name__ == "__main__":
    main()