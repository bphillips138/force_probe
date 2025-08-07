#!/usr/bin/env python3
"""
Force Probe Data Logger
Automatically connects to STM32 and streams position/force data
"""

import serial
import serial.tools.list_ports
import time
import csv
import sys
import os
from datetime import datetime
import threading
import queue
import select

class ForceProbeLogger:
    def __init__(self, log_to_file=True):
        self.serial_port = None
        self.log_to_file = log_to_file
        self.csv_file = None
        self.csv_writer = None
        self.current_filename = None
        
        # Data buffer for manual saves
        self.data_buffer = []
        self.buffer_lock = threading.Lock()
        
        # Input handling
        self.input_queue = queue.Queue()
        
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
                filename = f"force_probe_data_{timestamp}.csv"
                self.current_filename = filename
                self.csv_file = open(filename, 'w', newline='')
                self.csv_writer = csv.writer(self.csv_file)
                self.csv_writer.writerow(['Timestamp', 'Position', 'Force', 'Raw_Line'])
                print(f"✓ Logging data to {filename}")
            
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
    
    def input_thread(self):
        """Thread to handle keyboard input using simple input()"""
        while True:
            try:
                print("\n" + "="*30)
                print("COMMANDS: Type and press Enter")
                print("s = Save buffer with custom filename")
                print("c = Clear buffer") 
                print("q = Quit")
                print("Any other key = Continue streaming")
                print("="*30)
                
                command = input("Enter command: ").strip().lower()
                self.input_queue.put(command)
                
            except (EOFError, KeyboardInterrupt):
                # User pressed Ctrl+C or similar
                self.input_queue.put('q')
                break
    
    def save_buffer_to_file(self, filename):
        """Save current data buffer to specified file"""
        if not self.data_buffer:
            print("No data in buffer to save!")
            return False
        
        try:
            with open(filename, 'w', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(['Timestamp', 'Position', 'Force', 'Raw_Line'])
                
                with self.buffer_lock:
                    for row in self.data_buffer:
                        writer.writerow(row)
                
                print(f"✓ Saved {len(self.data_buffer)} data points to {filename}")
                return True
                
        except Exception as e:
            print(f"Error saving file: {e}")
            return False
    
    def clear_buffer(self):
        """Clear the data buffer"""
        with self.buffer_lock:
            buffer_size = len(self.data_buffer)
            self.data_buffer.clear()
            print(f"✓ Cleared buffer ({buffer_size} points removed)")
    
    def handle_command(self, command):
        """Handle user commands"""
        if command == 's':
            self.handle_save_command()
        elif command == 'c':
            self.clear_buffer()
        elif command == 'q':
            print("Quitting...")
            return False  # Signal to stop
        else:
            print("Continuing data stream...")
        return True  # Continue streaming
        """Handle the save command with custom filename"""
        print("\n" + "="*50)
        print("SAVE DATA")
        print("="*50)
        
        # Show current buffer status
        with self.buffer_lock:
            buffer_size = len(self.data_buffer)
        
        if buffer_size == 0:
            print("Buffer is empty - nothing to save!")
            print("Continue collecting data and try again.")
            return
        
        print(f"Current buffer contains {buffer_size} data points")
        
        # Get custom filename
        default_name = f"force_probe_manual_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        custom_name = input(f"Enter filename (or press Enter for '{default_name}'): ").strip()
        
        if not custom_name:
            custom_name = default_name
        
        # Add .csv extension if not present
        if not custom_name.lower().endswith('.csv'):
            custom_name += '.csv'
        
        # Check if file exists
        if os.path.exists(custom_name):
            overwrite = input(f"File '{custom_name}' exists. Overwrite? (y/N): ").lower()
            if overwrite != 'y':
                print("Save cancelled.")
                return
        
        # Save the file
        if self.save_buffer_to_file(custom_name):
            # Ask if user wants to clear buffer
            clear_choice = input("Clear buffer after saving? (Y/n): ").lower()
            if clear_choice != 'n':
                self.clear_buffer()
        
        print("="*50)
        print("Resuming data collection...")
        print("Press 's' to save again, Ctrl+C to quit")
        print("="*50 + "\n")
    
    def stream_data(self):
        """Main data streaming loop"""
        if not self.serial_port:
            print("Not connected to any device")
            return
        
        print("Streaming data...")
        print("A separate command window will appear for controls.")
        print("Format: [Timestamp] Position,Force")
        print("-" * 50)
        
        # Start input handling thread
        input_thread = threading.Thread(target=self.input_thread, daemon=True)
        input_thread.start()
        
        continue_streaming = True
        
        try:
            while continue_streaming:
                # Check for commands
                try:
                    command = self.input_queue.get_nowait()
                    continue_streaming = self.handle_command(command)
                    if not continue_streaming:
                        break
                except queue.Empty:
                    pass
                
                # Read serial data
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
                            
                            # Add to buffer
                            with self.buffer_lock:
                                self.data_buffer.append([timestamp, position, force, line])
                            
                            # Log to automatic CSV
                            if self.csv_writer:
                                self.csv_writer.writerow([timestamp, position, force, line])
                                self.csv_file.flush()  # Ensure data is written
                        else:
                            # Print unknown lines for debugging
                            print(f"[{timestamp}] RAW: {line}")
                    
                    except UnicodeDecodeError:
                        # Skip lines that can't be decoded
                        continue
                
                else:
                    # No data available, short sleep to prevent busy waiting
                    time.sleep(0.01)
                    
        except KeyboardInterrupt:
            print("\n\nReceived Ctrl+C - stopping data stream...")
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
            print(f"Automatic CSV file closed: {self.current_filename}")
        
        # Show final buffer status
        with self.buffer_lock:
            if self.data_buffer:
                print(f"Buffer contains {len(self.data_buffer)} unsaved data points")
                save_final = input("Save buffer to file before exit? (y/N): ").lower()
                if save_final == 'y':
                    filename = f"force_probe_final_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
                    self.save_buffer_to_file(filename)

def main():
    print("Force Probe Data Logger")
    print("=" * 30)
    
    # Configuration options
    log_to_file = True
    
    # Parse command line arguments
    if len(sys.argv) > 1:
        if '--no-log' in sys.argv:
            log_to_file = False
    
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